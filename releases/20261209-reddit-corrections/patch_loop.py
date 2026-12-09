"""Modify a single integer metadata value in an owned GGUF copy; never change tensors."""
import struct,sys,pathlib
sizes={0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
formats={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',10:'Q',11:'q'}
def read(f,fmt):
 n=struct.calcsize('<'+fmt); b=f.read(n)
 if len(b)!=n:raise ValueError('short GGUF')
 return struct.unpack('<'+fmt,b)[0]
def string(f,decode=False):
 n=read(f,'Q')
 if n>1<<32:raise ValueError('invalid string size')
 if decode:return f.read(n).decode()
 f.seek(n,1)
def skip(f,t):
 if t in sizes:f.seek(sizes[t],1)
 elif t==8:string(f)
 elif t==9:
  et=read(f,'I');n=read(f,'Q')
  if n>1<<32:raise ValueError('invalid array count')
  if et in sizes:f.seek(n*sizes[et],1)
  else:
   for _ in range(n):skip(f,et)
 else:raise ValueError('unsupported metadata type '+str(t))
def find(f,key):
 assert f.read(4)==b'GGUF' and read(f,'I') in (2,3)
 read(f,'Q'); n=read(f,'Q')
 assert n<100000
 for _ in range(n):
  k=string(f,True);t=read(f,'I')
  if k==key:
   assert t in formats,(k,t)
   pos=f.tell();return pos,formats[t],read(f,formats[t])
  skip(f,t)
 raise KeyError(key)
if __name__=='__main__':
 p,key,val=sys.argv[1:];val=int(val)
 with open(p,'r+b') as f:
  pos,fmt,old=find(f,key);f.seek(pos);f.write(struct.pack('<'+fmt,val));f.flush()
 with open(p,'rb') as f:assert find(f,key)[2]==val
 print('LOOP_METADATA_VERIFIED',p,key,old,val)
