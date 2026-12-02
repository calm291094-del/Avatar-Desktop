# Analizador de nivel de audio del microfono en tiempo real con indicador visual
# Usa: python audio_analizador.py [--umbral 30] [--duracion 60] [--dispositivo]

import sys, time, argparse, math

R='\033[0m';B='\033[1m';V='\033[32m';A='\033[33m';RO='\033[31m';C='\033[36m';M='\033[35m'

def analyze_audio(duracion=60, umbral=30, dispositivo=None):
    try:
        import pyaudio
    except ImportError:
        print(f"  {RO}Instala pyaudio: pip install pyaudio{R}"); return
    CHUNK=1024; FORMAT=pyaudio.paInt16; CHANNELS=1; RATE=16000
    p=pyaudio.PyAudio()
    dev_idx=None
    if dispositivo:
        for i in range(p.get_device_count()):
            info=p.get_device_info_by_index(i)
            if dispositivo.lower() in info['name'].lower() and info['maxInputChannels']>0:
                dev_idx=i; break
    try:
        stream=p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True,
                      input_device_index=dev_idx, frames_per_buffer=CHUNK)
    except Exception as e:
        print(f"  {RO}Error al abrir microfono: {e}{R}"); p.terminate(); return
    print(f"\n  {B}{M}Analizando audio... (Ctrl+C para detener, {duracion}s max){R}\n")
    start=time.time(); peak=0; samples=0; over_count=0
    try:
        while time.time()-start<duracion:
            data=stream.read(CHUNK, exception_on_overflow=False)
            values=[abs(int.from_bytes(data[i:i+2],'little',signed=True)) for i in range(0,len(data),2)]
            if not values: continue
            avg=sum(values)/len(values)
            pct=avg/32768*100
            peak=max(peak, pct)
            samples+=1
            if pct>umbral: over_count+=1
            bar_len=40; filled=int(bar_len*pct/100)
            c=V if pct<umbral*0.5 else A if pct<umbral else RO
            bar=c+'\u2588'*filled+'\u2591'*(bar_len-filled)+R
            print(f"\r  [{bar}] {pct:5.1f}%  Pico: {peak:.1f}%  Umbral: {umbral}%  Sobre: {over_count}", end='', flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt: pass
    stream.stop_stream(); stream.close(); p.terminate()
    avg_pct=peak/samples if samples else 0
    print(f"\n\n  {B}Resumen:{R}")
    print(f"  Pico maximo: {V}{peak:.1f}%{R}")
    print(f"  Veces sobre umbral ({umbral}%): {RO if over_count else V}{over_count}{R}")
    print()

def main():
    p=argparse.ArgumentParser(description='Analizador de audio del microfono')
    p.add_argument('--umbral',type=float,default=30,help='Umbral de alerta (%)')
    p.add_argument('--duracion',type=int,default=60,help='Duracion en segundos')
    p.add_argument('--dispositivo',help='Nombre del dispositivo de audio')
    args=p.parse_args()
    print(f"\n{B}{M}{'='*55}{R}")
    print(f"{B}{M}  ANALIZADOR DE AUDIO{R}")
    print(f"{B}{M}{'='*55}{R}")
    analyze_audio(args.duracion, args.umbral, args.dispositivo)

if __name__=='__main__': main()