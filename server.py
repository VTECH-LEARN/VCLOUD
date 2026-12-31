#!/usr/bin/env python3
"""VCloud: local file server. No dependencies outside Python 3.10+ stdlib."""
import argparse
import getpass
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import ssl
import stat
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote

VERSION = "1.0.0"
WEB = Path(__file__).parent / "web"
CHUNK = 1024 * 1024
SESSION_TTL = 12 * 3600
MEDIA = {
    ".jpg":"image/jpeg", ".jpeg":"image/jpeg", ".png":"image/png", ".gif":"image/gif",
    ".webp":"image/webp", ".avif":"image/avif", ".mp4":"video/mp4", ".m4v":"video/mp4",
    ".webm":"video/webm", ".mov":"video/quicktime", ".mp3":"audio/mpeg",
    ".m4a":"audio/mp4", ".wav":"audio/wav", ".ogg":"audio/ogg", ".flac":"audio/flac"
}
class APIError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message

def fail(status, message):
    raise APIError(status, message)

def path_parts(path):
    if path in ("", "/"): return []
    if path.startswith("/") or "\\" in path or "\x00" in path: fail(400, "Invalid path.")
    parts = path.split("/")
    for p in parts:
        if not p or p in (".", "..") or p.startswith(".") or len(p.encode("utf-8")) > 255 or any(ord(c)<32 or ord(c)==127 for c in p):
            fail(400, "Invalid or hidden path.")
    if len(parts)>64: fail(400,"Path too deep.")
    return parts

def safe_name(name):
    parts = path_parts(name)
    if len(parts)!=1: fail(400,"Enter one file or folder name.")
    return parts[0]

def rename_exclusive(fd, name, new_name):
    # Both macOS and Linux offer atomic no-replace rename.
    import ctypes
    lib=ctypes.CDLL(None,use_errno=True)
    if sys.platform=="darwin":
        fn=getattr(lib,"renameatx_np",None); flag=4  # RENAME_EXCL
    elif sys.platform.startswith("linux"):
        fn=getattr(lib,"renameat2",None); flag=1  # RENAME_NOREPLACE
    else:
        fn=None; flag=0
    if fn is None: fail(501,"Safe rename is not supported on this system.")
    fn.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    fn.restype=ctypes.c_int
    if fn(fd,os.fsencode(name),fd,os.fsencode(new_name),flag):
        err=ctypes.get_errno()
        raise OSError(err,os.strerror(err))

class Storage:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve(strict=True)
        if not self.root.is_dir(): raise ValueError("Storage must be a directory.")
        if self.root == Path("/") or self.root == Path.home().resolve():
            raise ValueError("Choose a dedicated shared folder, not / or your whole home directory.")
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    def directory(self, parts):
        fd = os.dup(self.fd)
        try:
            for p in parts:
                new_fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = new_fd
                if os.fstat(fd).st_dev != os.fstat(self.fd).st_dev: fail(403, "Mounted subfolders are not shared.")
            return fd
        except:
            os.close(fd)
            raise
    def listing(self, path):
        fd = self.directory(path_parts(path))
        try:
            result=[]
            for name in os.listdir(fd):
                try:
                    safe_name(name)
                    st=os.stat(name, dir_fd=fd, follow_symlinks=False)
                except (APIError, FileNotFoundError, UnicodeError): continue
                if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)): continue
                # Mounted subdirectories are deliberately excluded.
                if st.st_dev != os.fstat(self.fd).st_dev: continue
                result.append(dict(name=name, type="folder" if stat.S_ISDIR(st.st_mode) else "file",
                         size=st.st_size, modified=st.st_mtime, media=MEDIA.get(Path(name).suffix.lower())))
            result.sort(key=lambda a:(a["type"]!="folder",a["name"].casefold()))
            usage=shutil.disk_usage(self.root)
            return dict(items=result,path=path,storage=dict(total=usage.total,used=usage.used,free=usage.free))
        finally: os.close(fd)
    def parent(self,path):
        parts=path_parts(path)
        if not parts: fail(400,"Root cannot be modified.")
        return self.directory(parts[:-1]),parts[-1]
    def open_file(self,path):
        fd,name=self.parent(path)
        try:
            f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
            st=os.fstat(f)
            if not stat.S_ISREG(st.st_mode) or st.st_dev!=os.fstat(self.fd).st_dev:
                os.close(f); fail(404,"Not a regular file.")
            return f,st,name
        finally: os.close(fd)
    def mkdir(self,path):
        fd,name=self.parent(path)
        try: os.mkdir(name,0o700,dir_fd=fd)
        finally: os.close(fd)
    def rename(self,path,new_name):
        fd,name=self.parent(path)
        try:
            new_name=safe_name(new_name)
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)): fail(400,"Unsupported item.")
            try: os.stat(new_name,dir_fd=fd,follow_symlinks=False)
            except FileNotFoundError: pass
            else: fail(409,"An item with that name already exists.")
            rename_exclusive(fd,name,new_name)
        finally: os.close(fd)
    def delete(self,path):
        fd,name=self.parent(path)
        try:
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            if stat.S_ISDIR(st.st_mode): os.rmdir(name,dir_fd=fd)
            elif stat.S_ISREG(st.st_mode): os.unlink(name,dir_fd=fd)
            else: fail(400,"Unsupported item.")
        finally: os.close(fd)
    def upload(self,path,stream,length):
        fd,name=self.parent(path)
        tmp=".vcloud-upload-"+secrets.token_hex(16)
        try:
            if length > shutil.disk_usage(self.root).free: fail(507,"Not enough disk space.")
            f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
            with os.fdopen(f,"wb") as out:
                remaining=length
                while remaining:
                    b=stream.read(min(CHUNK,remaining))
                    if not b: fail(400,"Upload interrupted.")
                    out.write(b); remaining-=len(b)
                out.flush(); os.fsync(out.fileno())
            # Exclusive publication: never overwrite another file.
            rename_exclusive(fd,tmp,name)
        finally:
            try: os.unlink(tmp,dir_fd=fd)
            except FileNotFoundError: pass
            os.close(fd)

def password_hash(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=1,maxmem=64*1024*1024,dklen=32)
def load_config(state):
    f=state/"config.json"
    config=json.loads(f.read_text())
    config["salt"]=bytes.fromhex(config["salt"])
    config["hash"]=bytes.fromhex(config["hash"])
    return config
def initialize(args):
    state=Path(args.state).expanduser().resolve()
    root=Path(args.root).expanduser().resolve(strict=True)
    storage=Storage(root); os.close(storage.fd)
    if state==root or root in state.parents: raise ValueError("State folder must be outside shared storage.")
    state.mkdir(mode=0o700,parents=True,exist_ok=True)
    if (state/"config.json").exists(): raise ValueError("VCloud is already initialized. Use a separate --state path for a new instance.")
    password=getpass.getpass("Create password (12+ characters): ")
    if len(password)<12: raise ValueError("Use at least 12 characters.")
    if password!=getpass.getpass("Confirm password: "): raise ValueError("Passwords do not match.")
    salt=secrets.token_bytes(16)
    config=dict(username=args.username,root=str(root),salt=salt.hex(),hash=password_hash(password,salt).hex())
    fd=os.open(state/"config.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f: json.dump(config,f,indent=2)
    print("Created VCloud configuration for",root)

class CloudServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,address,config,storage,tls,hosts,max_upload):
        self.config=config; self.storage=storage; self.tls=tls; self.hosts=hosts
        self.max_upload=max_upload; self.tls_context=None
        self.sessions={}; self.attempts={}; self.lock=threading.Lock(); self.mutation_lock=threading.Lock()
        self.slots=threading.BoundedSemaphore(32)
        super().__init__(address,Handler)
    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request); return
        try: super().process_request(request,client_address)
        except: self.slots.release(); raise
    def process_request_thread(self,request,client_address):
        try: super().process_request_thread(request,client_address)
        finally: self.slots.release()
    def get_request(self):
        request,addr=super().get_request()
        request.settimeout(45)
        if self.tls_context:
            request=self.tls_context.wrap_socket(request,server_side=True,do_handshake_on_connect=False)
        return request,addr

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    server_version="VCloud/1.0"
    sys_version=""
    def log_message(self,fmt,*args):
        # Do not log paths, queries, credentials, or tokens.
        print(time.strftime("%H:%M:%S"),self.client_address[0],self.command, getattr(self,"response_status",""),file=sys.stderr)
    def send_response(self,code,message=None):
        self.response_status=code
        super().send_response(code,message)
    def headers_common(self):
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
    def respond(self,status,data,ctype="application/json",extra=None):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.headers_common()
        self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(data)))
        for k,v in (extra or {}).items(): self.send_header(k,v)
        self.end_headers()
        if self.command!="HEAD": self.wfile.write(data)
    def json_body(self):
        if self.headers.get_content_type()!="application/json": fail(415,"Expected JSON.")
        length=self.length()
        if length>16384: fail(413,"Request too large.")
        try:
            val=json.loads(self.rfile.read(length))
            if not isinstance(val,dict): raise ValueError()
            return val
        except (ValueError,UnicodeError): fail(400,"Invalid JSON.")
    def length(self):
        if self.headers.get("Transfer-Encoding"): fail(400,"Chunked requests are not supported.")
        try:
            v=int(self.headers.get("Content-Length",""))
            if v<0: raise ValueError()
            return v
        except ValueError: fail(411,"Content-Length required.")
    def host_check(self):
        host=self.headers.get("Host","").lower()
        if host not in self.server.hosts: fail(403,"Host not allowed. Check the server listen address.")
        self.origin=("https://" if self.server.tls else "http://")+host
    def same_origin(self):
        if self.headers.get("Origin") not in (None,self.origin): fail(403,"Cross-origin request blocked.")
        if self.headers.get("Sec-Fetch-Site") in ("cross-site","same-site"): fail(403,"Cross-origin request blocked.")
        if self.headers.get("X-VCloud-Request")!="1": fail(403,"Request verification failed.")
    def session(self,required=True):
        cookie=self.headers.get("Cookie","")
        match=re.search(r"(?:^|;\s*)vcloud_session=([A-Za-z0-9_-]{43})(?:;|$)",cookie)
        token=match.group(1) if match else ""
        with self.server.lock:
            session=self.server.sessions.get(token)
            if session and session["expires"]<=time.time():
                self.server.sessions.pop(token,None); session=None
        if required and not session: fail(401,"Sign in to continue.")
        return token,session
    def login(self):
        self.same_origin()
        body=self.json_body()
        ip=self.client_address[0]
        now=time.monotonic()
        with self.server.lock:
            self.server.attempts={k:v for k,v in self.server.attempts.items() if now-v[0]<300}
            first,count=self.server.attempts.get(ip,(now,0))
            if count>=8: fail(429,"Too many attempts. Try again in five minutes.")
            if len(self.server.attempts)>=1024 and ip not in self.server.attempts: fail(429,"Try again later.")
            self.server.attempts[ip]=(first,count+1)
        pw=body.get("password","")
        user=body.get("username","")
        if not isinstance(pw,str) or len(pw)>1024 or not isinstance(user,str): fail(400,"Invalid credentials.")
        # Limit concurrent expensive password hashing to avoid memory spikes.
        with self.server.mutation_lock:
            good=hmac.compare_digest(password_hash(pw,self.server.config["salt"]),self.server.config["hash"])
        if not good or user!=self.server.config["username"]: fail(401,"Incorrect username or password.")
        token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32)
        with self.server.lock:
            self.server.sessions={k:v for k,v in self.server.sessions.items() if v["expires"]>time.time()}
            if len(self.server.sessions)>=128: self.server.sessions.pop(next(iter(self.server.sessions)))
            old,_=self.session_unlocked()
            self.server.sessions.pop(old,None)
            self.server.sessions[token]=dict(csrf=csrf,expires=time.time()+SESSION_TTL)
            self.server.attempts.pop(ip,None)
        cookie=f"vcloud_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_TTL}"+("; Secure" if self.server.tls else "")
        self.respond(200,dict(ok=True,csrf=csrf,username=user),extra={"Set-Cookie":cookie})
    def session_unlocked(self):
        match=re.search(r"(?:^|;\s*)vcloud_session=([A-Za-z0-9_-]{43})(?:;|$)",self.headers.get("Cookie",""))
        token=match.group(1) if match else ""
        return token,self.server.sessions.get(token)
    def require_write(self):
        self.same_origin()
        token,s=self.session()
        if not hmac.compare_digest(self.headers.get("X-CSRF-Token",""),s["csrf"]): fail(403,"Invalid security token.")
        return token
    def send_file(self,path,preview):
        f,st,name=self.server.storage.open_file(path)
        with os.fdopen(f,"rb") as stream:
            size=st.st_size
            media=MEDIA.get(Path(name).suffix.lower())
            if preview and not media: fail(415,"Preview is not available for this format.")
            start,end,status=0,size-1,200
            rng=self.headers.get("Range")
            if rng:
                m=re.fullmatch(r"bytes=(\d*)-(\d*)",rng)
                valid=bool(m and (m[1] or m[2]) and size>0)
                if valid:
                    try:
                        if m[1]:
                            start=int(m[1]); end=min(int(m[2]),end) if m[2] else end
                        else: start=max(0,size-int(m[2]))
                        valid=0<=start<=end<size
                    except ValueError: valid=False
                if not valid:
                    self.respond(416,dict(error="Invalid range."),extra={"Content-Range":f"bytes */{size}"}); return
                status=206
            length=max(0,end-start+1)
            self.send_response(status); self.headers_common()
            self.send_header("Content-Type",media if preview else "application/octet-stream")
            self.send_header("Accept-Ranges","bytes")
            self.send_header("Content-Length",str(length))
            self.send_header("Content-Disposition",("inline" if preview else "attachment")+"; filename*=UTF-8''"+quote(name,safe=""))
            if status==206: self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command=="HEAD": return
            stream.seek(start)
            while length:
                b=stream.read(min(CHUNK,length))
                if not b: break
                self.wfile.write(b); length-=len(b)
    def dispatch(self):
        self.host_check()
        u=urlsplit(self.path)
        if len(self.path)>8192: fail(414,"URL too long.")
        q=parse_qs(u.query,keep_blank_values=True)
        path=q.get("path",[""])[0]
        route=u.path; method=self.command
        if method in ("GET","HEAD") and route in ("/","/app.js","/style.css"):
            filename={"/":"index.html","/app.js":"app.js","/style.css":"style.css"}[route]
            ctype={"/":"text/html; charset=utf-8","/app.js":"application/javascript; charset=utf-8","/style.css":"text/css; charset=utf-8"}[route]
            self.respond(200,(WEB/filename).read_bytes(),ctype); return
        if method=="POST" and route=="/api/login": self.login(); return
        if method=="GET" and route=="/api/session":
            _,s=self.session(False)
            self.respond(200,dict(authenticated=bool(s),csrf=s["csrf"] if s else None,username=self.server.config["username"] if s else None)); return
        self.session()
        if method=="GET" and route=="/api/files":
            self.respond(200,self.server.storage.listing(path)); return
        if method in ("GET","HEAD") and route in ("/api/download","/api/preview"):
            self.send_file(path,route=="/api/preview"); return
        if method=="POST" and route=="/api/logout":
            token=self.require_write()
            with self.server.lock: self.server.sessions.pop(token,None)
            self.respond(200,dict(ok=True),extra={"Set-Cookie":"vcloud_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"+("; Secure" if self.server.tls else "")}); return
        if method=="PUT" and route=="/api/upload":
            self.require_write()
            length=self.length()
            if length>self.server.max_upload: fail(413,"File exceeds upload size limit.")
            self.server.storage.upload(path,self.rfile,length)
            self.respond(201,dict(ok=True)); return
        if method=="POST" and route in ("/api/mkdir","/api/rename","/api/delete"):
            self.require_write(); b=self.json_body()
            p=b.get("path")
            if not isinstance(p,str): fail(400,"Path required.")
            with self.server.mutation_lock:
                if route=="/api/mkdir": self.server.storage.mkdir(p)
                elif route=="/api/rename":
                    if not isinstance(b.get("name"),str): fail(400,"Name required.")
                    self.server.storage.rename(p,b["name"])
                elif route=="/api/delete": self.server.storage.delete(p)
            self.respond(200,dict(ok=True)); return
        fail(404,"Not found.")
    def handle_request(self):
        try: self.dispatch()
        except APIError as e: self.respond(e.status,dict(error=e.message))
        except FileNotFoundError: self.respond(404,dict(error="File or folder not found."))
        except FileExistsError: self.respond(409,dict(error="An item with this name already exists."))
        except (PermissionError,NotADirectoryError): self.respond(403,dict(error="Access denied or unsupported folder."))
        except (BrokenPipeError,ConnectionResetError,TimeoutError): pass
        except OSError as e:
            import errno
            code={errno.ENOTEMPTY:(409,"Folder is not empty."),errno.ELOOP:(403,"Symbolic links are not supported."),errno.ENOSPC:(507,"Not enough disk space.")}.get(e.errno,(500,"Storage operation failed."))
            self.respond(code[0],dict(error=code[1]))
        except Exception:
            self.respond(500,dict(error="Unexpected server error."))
    do_GET=do_HEAD=do_POST=do_PUT=handle_request

def serve(args):
    state=Path(args.state).expanduser().resolve()
    config=load_config(state); storage=Storage(config["root"])
    tls=bool(args.cert and args.key)
    if bool(args.cert)!=bool(args.key): raise ValueError("Provide both --cert and --key.")
    ip=ipaddress.IPv4Address(args.listen)
    if not ip.is_loopback and not tls and not args.private_http:
        raise ValueError("Non-loopback access requires TLS (--cert and --key) or explicit --private-http on a trusted VPN/LAN.")
    if args.private_http and not (ip.is_private and not ip.is_unspecified):
        raise ValueError("--private-http requires a specific private IPv4 bind address (not 0.0.0.0).")
    if ip.is_unspecified and not args.host: raise ValueError("Wildcard binding requires explicit --host addresses.")
    hostnames=set(args.host or [])
    if not ip.is_unspecified: hostnames.add(str(ip))
    if ip.is_loopback: hostnames.add("localhost")
    hosts=set()
    for h in hostnames:
        h=h.lower()
        if not re.fullmatch(r"[a-z0-9.-]+",h): raise ValueError("Invalid host name.")
        hosts.add(f"{h}:{args.port}")
        if args.port==(443 if tls else 80): hosts.add(h)
    server=CloudServer((str(ip),args.port),config,storage,tls,hosts,args.max_upload_gb*1024**3)
    if tls:
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(args.cert,args.key)
        server.tls_context=context
    print(f"VCloud {VERSION} | shared folder: {storage.root}",flush=True)
    for h in sorted(hostnames): print(f"Open {'https' if tls else 'http'}://{h}:{args.port}",flush=True)
    if not tls and not ip.is_loopback: print("WARNING: HTTP is not encrypted by VCloud. Use only inside your trusted encrypted VPN.",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nVCloud stopped.")
    finally: server.server_close(); os.close(storage.fd)
def main():
    ap=argparse.ArgumentParser(description="Self-hosted VCloud personal storage.")
    ap.add_argument("--state",default="~/.vcloud",help="Private configuration directory.")
    sub=ap.add_subparsers(dest="command",required=True)
    a=sub.add_parser("init"); a.add_argument("--root",required=True); a.add_argument("--username",default="vishal")
    a=sub.add_parser("serve"); a.add_argument("--listen",default="127.0.0.1"); a.add_argument("--port",type=int,default=8787)
    a.add_argument("--host",action="append",help="Additional allowed hostname (repeatable).")
    a.add_argument("--cert"); a.add_argument("--key"); a.add_argument("--private-http",action="store_true")
    a.add_argument("--max-upload-gb",type=int,default=20)
    args=ap.parse_args()
    try:
        if args.command=="init": initialize(args)
        else:
            if args.max_upload_gb<=0: raise ValueError("Upload limit must be positive.")
            serve(args)
    except (ValueError,OSError,KeyError) as e: ap.exit(1,f"VCloud: {e}\n")
if __name__=="__main__": main()
