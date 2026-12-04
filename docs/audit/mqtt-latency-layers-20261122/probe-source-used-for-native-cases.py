"""Bounded loopback-only timing probe; diagnostics, not product acceptance.

Interposes on the installed Paho client's queue/socket/dispatch boundaries in
child processes. Original CLI and storage code remain unchanged. Socket-read
time is application observation time, not a kernel packet-arrival timestamp.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/'spikes/SP-02/src/cli.py'
sys.path.insert(0,str(ROOT))


class Frames:
    def __init__(self):self.buffer=bytearray();self.first=None
    def feed(self,data,start,end):
        if not self.buffer:self.first=(start,end)
        self.buffer.extend(data);found=[]
        while len(self.buffer)>1:
            length=0;multiplier=1;position=1
            while True:
                if position>=len(self.buffer):return found
                byte=self.buffer[position];position+=1;length+=(byte&127)*multiplier
                if not byte&128:break
                multiplier*=128
                if multiplier>128**3:raise ValueError('invalid MQTT length')
            total=position+length
            if len(self.buffer)<total:break
            packet=bytes(self.buffer[:total]);del self.buffer[:total]
            if packet[0]&240==48:
                size=int.from_bytes(packet[position:position+2],'big');payload=position+2+size
                if (packet[0]>>1)&3:payload+=2
                row=json.loads(packet[payload:].decode('utf-8'))
                found.append(dict(observation_id=row['observation_id'],sensor_type=row['sensor_type'],seq=row['seq'],first_begin=self.first[0],first_return=self.first[1],last_return=end))
            self.first=(start,end) if self.buffer else None
        if len(self.buffer)>1048576:raise ValueError('probe frame buffer limit')
        return found


def traced_child(args):
    import runpy
    sys.path.insert(0,str(CLI.parent))
    import paho.mqtt.client as mqtt
    original=mqtt.Client;events=[]
    def event(kind,**fields):events.append(dict(kind=kind,role=args.trace_role,native_thread=threading.get_native_id(),**fields))
    class Client(original):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw);self.send_frames=Frames();self.recv_frames=Frames()
        def _sock_send(self,buf):
            start=time.perf_counter();count=super()._sock_send(buf);end=time.perf_counter()
            for row in self.send_frames.feed(bytes(buf[:count]),start,end):event('socket_send',**row)
            return count
        def _sock_recv(self,size):
            start=time.perf_counter();data=super()._sock_recv(size);end=time.perf_counter()
            for row in self.recv_frames.feed(data,start,end):event('socket_recv',**row)
            return data
        def _packet_queue(self,command,packet,mid,qos,info=None):
            start=time.perf_counter();identity=None
            if command&240==48:
                parsed=Frames().feed(packet,start,start)
                if parsed:identity=parsed[0]['observation_id']
                if parsed and args.trace_role=='publish' and args.queue_hold_ms and parsed[0]['seq']%20==0:
                    held=time.perf_counter();time.sleep(args.queue_hold_ms/1000);event('injection',observation_id=identity,layer='before_queue',begin=held,end=time.perf_counter())
            value=super()._packet_queue(command,packet,mid,qos,info)
            if identity:event('queue',observation_id=identity,begin=start,end=time.perf_counter())
            return value
        def _handle_on_message(self,message):
            dispatch=time.perf_counter();row=json.loads(message.payload);identity=row['observation_id']
            event('dispatch',observation_id=identity,begin=dispatch)
            if args.dispatch_hold_ms and row['seq']%20==10:
                held=time.perf_counter();time.sleep(args.dispatch_hold_ms/1000);event('injection',observation_id=identity,layer='dispatch_before_callback',begin=held,end=time.perf_counter())
            if args.callback_mode=='noop':
                start=time.perf_counter();self.ack(message.mid,message.qos)
                event('callback',observation_id=identity,begin=start,end=time.perf_counter(),mode='noop_ack_only');return
            callback=self.on_message
            def wrapped(*values):
                start=time.perf_counter()
                try:return callback(*values)
                finally:event('callback',observation_id=identity,begin=start,end=time.perf_counter(),mode='original_cli_storage')
            self.on_message=wrapped
            try:return super()._handle_on_message(message)
            finally:self.on_message=callback
    mqtt.Client=Client
    sys.argv=[str(CLI),*args.cli_args]
    try:runpy.run_path(str(CLI),run_name='__main__')
    finally:
        (args.output/(args.trace_role+'-trace.jsonl')).write_text(''.join(json.dumps(row)+'\n' for row in events),encoding='utf-8')


def prefill(directory,count):
    sys.path.insert(0,str(ROOT/'spikes/SP-02/src'))
    from core import Journal,sample,normalize,identity
    db=Journal(directory/'journal.sqlite');records=[];attempts=[]
    for index in range(count):
        row=normalize(json.dumps(sample(index//3,['flow','water','presence'][index%3],'diagnostic-prefill',device_id='layerprobe01')),'layerprobe01','simulation')
        body=json.dumps({k:v for k,v in row.items() if k!='received_at'},sort_keys=True,separators=(',',':'))
        records.append((row['observation_id'],json.dumps(identity(row),separators=(',',':')),body));attempts.append(('new',json.dumps(row)))
    try:
        with db.db:
            db.db.executemany('INSERT INTO observations VALUES(?,?,?)',records)
            db.db.executemany('INSERT INTO attempts(classification,body) VALUES(?,?)',attempts)
    finally:db.close()


def summarize(output):
    import statistics
    pub={row['observation_id']:row for row in map(json.loads,(output/'publisher-timings.jsonl').read_text().splitlines())}
    traces={role:[json.loads(s) for s in (output/(role+'-trace.jsonl')).read_text().splitlines()] for role in ('publish','subscribe')}
    maps={role:{kind:{r['observation_id']:r for r in rows if r['kind']==kind} for kind in ('queue','socket_send','socket_recv','dispatch','callback')} for role,rows in traces.items()}
    callbacks=sorted(maps['subscribe']['callback'].values(),key=lambda r:r['begin']);previous={r['observation_id']:callbacks[i-1] if i else None for i,r in enumerate(callbacks)}
    broker_file=output/'broker-events.jsonl';broker={};offset=0
    if broker_file.exists():
        offset=json.loads((output/'clock-calibration.json').read_text())['offset_seconds']
        for row in map(json.loads,broker_file.read_text().splitlines()):
            broker.setdefault(row['observation_id'],{})[row['kind']]=row['qpc']/row['frequency']+offset
    rows=[];missing=[]
    for identity,start in pub.items():
        try:
            queue=maps['publish']['queue'][identity];send=maps['publish']['socket_send'][identity];recv=maps['subscribe']['socket_recv'][identity];dispatch=maps['subscribe']['dispatch'][identity];callback=maps['subscribe']['callback'][identity]
        except KeyError:missing.append(identity);continue
        before=previous[identity];t=start['publish_start']
        values=dict(publish_to_send_begin=send['first_begin']-t,publish_to_queue_begin=queue['begin']-t,queue_to_send_begin=send['first_begin']-queue['begin'],send_call=send['last_return']-send['first_begin'],send_return_to_first_recv=recv['first_return']-send['last_return'],recv_assembly=recv['last_return']-recv['first_return'],recv_to_dispatch=dispatch['begin']-recv['last_return'],dispatch_to_callback=callback['begin']-dispatch['begin'],publish_to_callback=callback['begin']-t,callback_duration=callback['end']-callback['begin'])
        if broker_file.exists():
            if identity not in broker or set(broker[identity])!={'broker_in','broker_out'}:missing.append(identity);continue
            incoming=broker[identity]['broker_in'];outgoing=broker[identity]['broker_out']
            values.update(send_return_to_broker_in=incoming-send['last_return'],broker_in_to_out=outgoing-incoming,broker_out_to_first_recv=recv['first_return']-outgoing)
        rows.append(dict(observation_id=identity,sensor_type=recv['sensor_type'],seq=recv['seq'],seconds=values,previous_callback_end_before_publish_seconds=None if before is None else t-before['end']))
    def stats(key):
        values=sorted(r['seconds'][key]*1000 for r in rows)
        return dict(n=len(values),p50_ms=statistics.median(values),p95_ms=values[max(0,__import__('math').ceil(len(values)*.95)-1)],max_ms=max(values),negative_values=sum(v<0 for v in values)) if values else None
    summary=dict(status='COMPLETE' if not missing and len(rows)==len(pub) else 'INCOMPLETE',messages=len(pub),matched=len(rows),missing=missing,stats={key:stats(key) for key in rows[0]['seconds']} if rows else {},outliers_over_10ms=[r for r in rows if r['seconds']['publish_to_callback']>=.01],scope='same-host endpoints; send-return-to-first-recv is broker + OS + receiving-thread scheduling, not pure network or broker time')
    summary['injections']=[r for values in traces.values() for r in values if r['kind']=='injection']
    (output/'joined.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8');(output/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return summary


def run(args):
    if not 1<=args.messages<=1200 or not .01<=args.interval<=1 or not 0<=args.prefill<=12000 or not 1024<=args.port<=65535 or any(not 0<=v<=50 for v in (args.queue_hold_ms,args.dispatch_hold_ms)):raise ValueError('bounded diagnostic arguments required')
    if not args.broker.is_file():raise ValueError('existing broker required')
    with socket.socket() as probe:probe.bind(('127.0.0.1',args.port))
    args.output=args.output.resolve();args.output.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(ROOT/'spikes/SP-02/src'));from core import sample
    manifest=[sample(i//3,['flow','water','presence'][i%3],'diagnostic-probe',device_id='layerprobe01') for i in range(args.messages)]
    (args.output/'manifest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in manifest),encoding='utf-8')
    if args.prefill:prefill(args.output,args.prefill)
    config=args.output/'broker.conf';config.write_text(f'listener {args.port} 127.0.0.1\nallow_anonymous true\npersistence false\n',encoding='utf-8')
    if args.broker_plugin:
        import ctypes
        plugin=args.broker_plugin.resolve();relative_plugin=plugin.relative_to(ROOT).as_posix();relative_trace=(args.output/'broker-events.jsonl').relative_to(ROOT).as_posix()
        if not plugin.is_file() or not relative_plugin.isascii() or not relative_trace.isascii():raise ValueError('plugin and trace must use workspace-relative ASCII paths')
        with config.open('a',encoding='utf-8') as stream:stream.write(f'plugin {relative_plugin}\nplugin_opt_trace_file {relative_trace}\n')
        counter=ctypes.c_longlong();frequency=ctypes.c_longlong();api=ctypes.windll.kernel32;api.QueryPerformanceFrequency(ctypes.byref(frequency));calibration=[]
        for _ in range(20):
            a=time.perf_counter();api.QueryPerformanceCounter(ctypes.byref(counter));b=time.perf_counter();calibration.append(dict(before=a,after=b,qpc=counter.value,frequency=frequency.value))
        best=min(calibration,key=lambda r:r['after']-r['before']);offset=(best['before']+best['after'])/2-best['qpc']/best['frequency']
        (args.output/'clock-calibration.json').write_text(json.dumps(dict(offset_seconds=offset,uncertainty_seconds=(best['after']-best['before'])/2,samples=calibration),indent=2),encoding='utf-8')
    children=[];logs=[];receipt={};result=None
    def launch(name,command):
        log=(args.output/(name+'.log')).open('w',encoding='utf-8');logs.append(log)
        process=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0);children.append((name,process));return process
    def wait_until(check,process,seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if process.poll() is not None:raise RuntimeError('diagnostic child exited early')
            if check():return
            time.sleep(.05)
        raise TimeoutError('diagnostic readiness timeout')
    from mqtt_awake_runner import system_required
    try:
        with system_required() as receipt:
            broker=launch('broker',[str(args.broker),'-c',str(config),'-v'])
            wait_until(lambda:f'Opening ipv4 listen socket on port {args.port}.' in (args.output/'broker.log').read_text(errors='replace'),broker,10)
            duration=args.messages*(args.interval+.03)+10
            prefix=[sys.executable,str(Path(__file__).resolve()),'--execute','--output',str(args.output),'--callback-mode',args.callback_mode,'--queue-hold-ms',str(args.queue_hold_ms),'--dispatch-hold-ms',str(args.dispatch_hold_ms)]
            subscriber=launch('subscriber',prefix+['--trace-role','subscribe','--cli-args','subscribe','--directory',str(args.output),'--port',str(args.port),'--device-id','layerprobe01','--seconds',str(duration),'--timing-evidence'])
            wait_until(lambda:'READY' in (args.output/'subscriber.log').read_text(errors='replace'),subscriber,12)
            publisher=launch('publisher',prefix+['--trace-role','publish','--cli-args','publish','--directory',str(args.output),'--port',str(args.port),'--device-id','layerprobe01','--interval',str(args.interval),'--timing-evidence'])
            publisher.wait(timeout=duration+20);subscriber.wait(timeout=duration+20)
            if publisher.returncode or subscriber.returncode:raise RuntimeError('diagnostic client failed; inspect logs')
            result=summarize(args.output)
    finally:
        for name,process in reversed(children):
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
        for log in logs:log.close()
        import importlib.metadata
        import paho.mqtt.client as paho_client
        meta=dict(callback_mode=args.callback_mode,prefill_rows=args.prefill,messages=args.messages,interval=args.interval,queue_hold_ms=args.queue_hold_ms,dispatch_hold_ms=args.dispatch_hold_ms,broker_sha256=hashlib.sha256(args.broker.read_bytes()).hexdigest(),cli_sha256=hashlib.sha256(CLI.read_bytes()).hexdigest(),probe_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),paho_version=importlib.metadata.version('paho-mqtt'),paho_client_sha256=hashlib.sha256(Path(paho_client.__file__).read_bytes()).hexdigest(),broker_plugin_sha256=hashlib.sha256(args.broker_plugin.read_bytes()).hexdigest() if args.broker_plugin else None,power_request=receipt,children=[dict(name=name,pid=p.pid,exit_code=p.poll()) for name,p in children],product_acceptance=False)
        (args.output/'run-meta.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    print(json.dumps(result));return 0 if result and result['status']=='COMPLETE' else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');parser.add_argument('--output',type=Path,required=True);parser.add_argument('--trace-role',choices=['publish','subscribe']);parser.add_argument('--callback-mode',choices=['storage','noop'],default='storage');parser.add_argument('--messages',type=int,default=120);parser.add_argument('--interval',type=float,default=1/3);parser.add_argument('--prefill',type=int,default=0);parser.add_argument('--queue-hold-ms',type=float,default=0);parser.add_argument('--dispatch-hold-ms',type=float,default=0);parser.add_argument('--broker',type=Path,default=Path('C:/Program Files/mosquitto/mosquitto.exe'));parser.add_argument('--broker-plugin',type=Path);parser.add_argument('--port',type=int,default=18895);parser.add_argument('--cli-args',nargs=argparse.REMAINDER,default=[])
    args=parser.parse_args()
    if not args.execute:parser.error('explicit --execute required')
    if args.trace_role:traced_child(args);return 0
    return run(args)


if __name__=='__main__':raise SystemExit(main())
