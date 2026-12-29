"""One LAN listener for encrypted CUPSLink and IPP/IPPS, using Ubuntu's native CUPS."""
import asyncio
import ipaddress
import logging
import os
import signal
import socket
import ssl
import threading
import time
import uvicorn
from uvicorn.protocols.http.h11_impl import H11Protocol
from ipp_bridge import Bridge, PORT, recent
import app

log=logging.getLogger('uvicorn.error')

def short(s,limit):
    return str(s).encode('utf-8')[:limit].decode('utf-8','ignore')

CUPS_PRINTER_REMOTE=0x0002

def records(q,attrs,host,address):
    # Based on the fields published by scheduler/dirsvc.c in OpenPrinting CUPS.
    # Only announce formats and capabilities reported by the real queue.
    desc=q.get('info') or q['name']
    name=short(desc+' @ '+host,63)
    formats=attrs.get('document-format-supported',[])
    if isinstance(formats,str): formats=[formats]
    pdl=','.join(f for f in ['application/pdf','image/pwg-raster','image/urf','image/jpeg',
                              'image/png','application/postscript','text/plain'] if f in formats)
    if not pdl: raise ValueError('Geen ondersteund documentformaat voor '+q['name'])
    txt=['txtvers=1','qtotal=1','rp=printers/'+q['name'],'ty='+(q.get('model') or desc),
         'note='+(q.get('location') or ''),'product=('+desc+')','pdl='+pdl,'priority=0',
         'Color='+('T' if attrs.get('color-supported') else 'F'),
         'Duplex='+('T' if 'two-sided-long-edge' in attrs.get('sides-supported',[]) else 'F'),
         'adminurl=https://'+address+':8631/']
    # Match scheduler/dirsvc.c. cups-filters' driverless backend excludes
    # remote CUPS queues by the presence of printer-type in DNS-SD TXT.
    kind=attrs.get('printer-type')
    if not isinstance(kind,int): kind=q.get('printerType',0)
    if not isinstance(kind,int): kind=0
    txt.append('printer-type=0x%X'%((kind | CUPS_PRINTER_REMOTE) & 0xffffffff))
    if attrs.get('printer-uuid'): txt.append('UUID='+attrs['printer-uuid'].removeprefix('urn:uuid:'))
    # Forward only a value reported by the queue. Do not invent certification.
    version=attrs.get('mopria-certified')
    if isinstance(version,str) and version:
        txt.append('mopria-certified='+version)
    urf=attrs.get('urf-supported')
    if urf: txt.append('URF='+(','.join(urf) if isinstance(urf,(tuple,list)) else urf))
    return name,tuple(short(v,255) for v in txt)

def publish(group,interface,items):
    # IPv4 on the selected LAN interface, matching the address we actually bind.
    for name,txt in items:
        for kind in ('_ipp._tcp','_ipps._tcp'):
            group.AddService(interface,0,0,name,kind,'','',PORT,[list(t.encode()) for t in txt])
            for sub in ('_cups','_universal'):
                if sub=='_universal' and not any(t.startswith('URF=') for t in txt): continue
                group.AddServiceSubtype(interface,0,0,name,kind,'',sub+'._sub.'+kind)
    if items: group.Commit()

def advertiser(address,interface):
    import dbus
    svc='org.freedesktop.Avahi'
    bus=group=None
    previous=None
    while True:
        try:
            with app.db() as d: enabled=app.get(d,'announce',os.getenv('PRINT_ANNOUNCE','1'))=='1'
            if bus is None:
                bus=dbus.SystemBus(private=True)
                server=dbus.Interface(bus.get_object(svc,'/'),svc+'.Server')
                group=dbus.Interface(bus.get_object(svc,server.EntryGroupNew()),svc+'.EntryGroup')
            items=[]
            if enabled:
                c=app.connection()
                classes=c.getClasses()
                for q in app.printers(c):
                    if q['shared'] and q['name'] not in classes:
                        attrs=c.getPrinterAttributes(q['name'])
                        items.append(records(q,attrs,str(server.GetHostName()),address))
            if items!=previous:
                group.Reset()
                publish(group,interface,items)
                previous=items
            state=group.GetState()
            if state in (3,4): raise RuntimeError('Naamconflict of fout bij Avahi')
            app.status['discovery']='Uit' if not enabled else ('Geen gedeelde printer' if not items else
                ('Actief op 8631' if state==2 else 'Aanmelden bij Avahi…'))
        except Exception as exc:
            app.status['discovery']='Netwerkdetectie mislukt · '+str(exc)[:180]
            if bus:
                try: bus.close()
                except Exception: pass
            bus=group=previous=None
        time.sleep(8)

async def adopt(client,context,config,state):
    """Peek the first byte without consuming the TLS ClientHello."""
    loop=asyncio.get_running_loop()
    secure=False
    peer=None
    try:
        peer=client.getpeername()[0]
        ready=loop.create_future()
        def wake():
            if not ready.done(): ready.set_result(None)
        loop.add_reader(client.fileno(),wake)
        try: await asyncio.wait_for(ready,8)
        finally: loop.remove_reader(client.fileno())
        first=client.recv(1,socket.MSG_PEEK)
        if not first: return
        secure=first==b'\x16'
        await loop.connect_accepted_socket(lambda:H11Protocol(config,state,{}),client,
                 ssl=context if secure else None,ssl_handshake_timeout=10 if secure else None)
        client=None
    except (OSError,asyncio.TimeoutError,ConnectionError):
        if secure and peer and peer!=os.getenv('ADDRESS'):
            recent.appendleft(dict(ts=int(time.time()),ip=peer,protocol='TLS',path='',
                                   operation='Verbinding',result='TLS-opbouw afgebroken (web of IPPS)'))
    finally:
        if client is not None: client.close()

async def listen(listener,context,web,networks):
    config=uvicorn.Config(web,http='h11',ws='none',interface='asgi3',lifespan='off',
                          proxy_headers=False,server_header=False,timeout_keep_alive=10)
    config.load()
    state=uvicorn.Server(config).server_state
    pending=set()
    listener.setblocking(False)
    loop=asyncio.get_running_loop()
    try:
        while True:
            client,peer=await loop.sock_accept(listener)
            if not any(ipaddress.ip_address(peer[0]) in n for n in networks) or len(pending)+len(state.connections)>=96:
                client.close()
                continue
            t=asyncio.create_task(adopt(client,context,config,state))
            pending.add(t)
            t.add_done_callback(pending.discard)
    finally:
        listener.close()
        for t in pending: t.cancel()
        for protocol in list(state.connections): protocol.shutdown()
        if state.tasks: await asyncio.wait(list(state.tasks),timeout=20)

async def main():
    address=os.environ['ADDRESS']
    network=ipaddress.ip_network(os.environ['PRINT_LAN'])
    # Optional VPN range, for example Tailscale. Unset means LAN only.
    networks=[network,*map(ipaddress.ip_network,os.getenv('PRINT_VPN','').split())]
    interface=socket.if_nametoindex(os.environ['PRINT_INTERFACE'])
    if ipaddress.ip_address(address) not in network: raise ValueError('Onjuist LAN-adres')
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain('/etc/cupslink/server.crt','/etc/cupslink/server.key')
    listener=socket.create_server((address,PORT),backlog=100)
    app.start()
    threading.Thread(target=advertiser,args=(address,interface),daemon=True).start()
    task=asyncio.create_task(listen(listener,context,Bridge(app.app,app.connection,address,app.record_title,standard=app.epson),networks))
    for sig in (signal.SIGTERM,signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig,task.cancel)
    try: await task
    except asyncio.CancelledError: pass

if __name__=='__main__': asyncio.run(main())
