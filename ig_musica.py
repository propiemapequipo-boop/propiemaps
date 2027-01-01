# Música propia, sintetizada: bombo, clap, hats, bajo y acordes. uso: audio.py salida.wav segundos "golpes en s,..." [tonica]
import numpy as np,sys,wave
out,dur,hits=sys.argv[1],float(sys.argv[2]),[float(x) for x in sys.argv[3].split(',') if x]
root=float(sys.argv[4]) if len(sys.argv)>4 else 55.0
S=44100;N=int(S*dur);L=np.zeros(N+S*2);R=np.zeros(N+S*2);rng=np.random.default_rng(3)
def put(x,t,g=1,pan=0):
    i=int(t*S);x=x[:max(0,len(L)-i)];L[i:i+len(x)]+=x*g*(1-pan);R[i:i+len(x)]+=x*g*(1+pan)
def env(d,k): t=np.arange(int(S*d))/S; return t,np.exp(-t*k)
def kick(): t,e=env(.32,11); return np.sin(2*np.pi*(48*t+ (110/32)*(1-np.exp(-32*t))))*e
def hp(x): return np.diff(x,prepend=0)
def hat(d=.05,k=90): t,e=env(d,k); return hp(rng.standard_normal(len(t)))*e
def clap(): t,e=env(.18,26); return hp(rng.standard_normal(len(t)))*e
def pad(f,d):
    t=np.arange(int(S*d))/S; x=sum(np.sin(2*np.pi*f*m*t)/m**1.6 for m in(1,2,3,4)); a=np.minimum(1,t/.02)*np.exp(-t*2.2); return x*a
def bass(f,d): t=np.arange(int(S*d))/S; return np.tanh(2*np.sin(2*np.pi*f*t))*np.minimum(1,t/.005)*np.exp(-t*5)
beat=60/112;prog=[0,-4,3,-2]
n=int(dur/beat)+1
for b in range(n):
    t=b*beat;r=root*2**(prog[(b//4)%4]/12)
    if t>dur-1.0: break
    put(kick(),t,.85)
    if b%2==1: put(clap(),t,.22)
    put(hat(),t+beat/2,.16,.3)
    for k in(.25,.75): put(hat(.03,140),t+beat*k,.07,-.3)
    for k in(.5,.75): put(bass(r,beat*.3),t+beat*k,.28)
    if b%4 in(0,) or b%4==2:
        mi=[3,4,4,4][(b//4)%4]
        for s in(0,mi,7): put(pad(r*4*2**(s/12),.9),t+(beat*.5 if b%4==2 else 0),.07,(s-3)/12)
for h in hits:
    t,e=env(.5,9); put((np.sin(2*np.pi*880*t)+.5*np.sin(2*np.pi*1320*t))*e,h,.16)
    t=np.arange(int(S*.25))/S; put(hp(rng.standard_normal(len(t)))*(t/.25)**2,max(0,h-.25),.15)
x=np.stack([L[:N],R[:N]],1); f=int(S*.6); x[-f:]*=np.linspace(1,0,f)[:,None]
x=np.tanh(x*1.1); x=x/np.abs(x).max()*.89
w=wave.open(out,'wb');w.setnchannels(2);w.setsampwidth(2);w.setframerate(S);w.writeframes((x*32767).astype('<i2').tobytes());w.close()
