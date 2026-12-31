import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
import sys
from urllib.parse import urlencode
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

class CloudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)/"shared";cls.root.mkdir()
        (cls.root/"hello.txt").write_text("hello world")
        (cls.root/"movie.mp4").write_bytes(b"0123456789")
        (cls.root/"hidden.html").write_text("<script>alert(1)</script>")
        (cls.root/".secret").write_text("hidden")
        outside=Path(cls.tmp.name)/"outside";outside.mkdir();(outside/"secret.txt").write_text("private")
        (cls.root/"escape").symlink_to(outside,target_is_directory=True)
        (cls.root/"link.txt").symlink_to(outside/"secret.txt")
        salt=os.urandom(16)
        config={"username":"vishal","salt":salt,"hash":server.password_hash("secure-demo-password",salt)}
        cls.http=server.CloudServer(("127.0.0.1",0),config,server.Storage(cls.root),False,{"127.0.0.1"},10*1024**2)
        cls.port=cls.http.server_address[1]
        cls.http.hosts={f"127.0.0.1:{cls.port}"}
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
        status,headers,data=cls.request("POST","/api/login",{"username":"vishal","password":"secure-demo-password"},{"X-VCloud-Request":"1"})
        assert status==200,(status,data)
        cls.cookie=headers["Set-Cookie"].split(";")[0]
        cls.csrf=json.loads(data)["csrf"]
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();os.close(cls.http.storage.fd);cls.tmp.cleanup()
    @classmethod
    def request(cls,method,path,body=None,headers=None):
        headers=dict(headers or {})
        if isinstance(body,dict):
            body=json.dumps(body);headers["Content-Type"]="application/json"
        c=http.client.HTTPConnection("127.0.0.1",cls.port,timeout=10)
        c.request(method,path,body=body,headers=headers)
        r=c.getresponse(); status=r.status; headers=dict(r.getheaders()); data=r.read();c.close()
        return status,headers,data
    def auth(self,method,path,body=None,extra=None):
        headers={"Cookie":self.cookie,"X-VCloud-Request":"1","X-CSRF-Token":self.csrf}
        headers.update(extra or {})
        return self.request(method,path,body,headers)
    def get(self,path,extra=None):return self.auth("GET",path,extra=extra)
    def q(self,route,p):return "/api/"+route+"?"+urlencode({"path":p})
    def test_auth_required(self):
        self.assertEqual(self.request("GET","/api/files")[0],401)
        self.assertEqual(self.request("GET","/api/session")[0],200)
        self.assertEqual(self.request("GET","/api/files",headers={"Host":"evil.com"})[0],403)
        self.assertEqual(self.request("POST","/api/login",{"username":"vishal","password":"wrong-password"},{"X-VCloud-Request":"1"})[0],401)
    def test_listing_excludes_symlinks_and_hidden(self):
        st,_,data=self.get("/api/files")
        self.assertEqual(st,200)
        names={x["name"] for x in json.loads(data)["items"]}
        self.assertIn("hello.txt",names)
        self.assertFalse(names.intersection({".secret","escape","link.txt"}))
    def test_traversal_and_symlinks(self):
        for p in ["../outside/secret.txt","/etc/passwd","escape/secret.txt","link.txt",".secret","hello.txt/../x","a\\b"]:
            self.assertIn(self.get(self.q("download",p))[0],(400,403,404),p)
    def test_csrf_and_origin(self):
        self.assertEqual(self.request("POST","/api/mkdir",{"path":"bad"},{"Cookie":self.cookie,"X-VCloud-Request":"1"})[0],403)
        self.assertEqual(self.auth("POST","/api/mkdir",{"path":"bad"},{"Origin":"https://evil.com"})[0],403)
        self.assertFalse((self.root/"bad").exists())
    def test_file_operations(self):
        self.assertEqual(self.auth("POST","/api/mkdir",{"path":"testfolder"})[0],200)
        u=self.q("upload","testfolder/hello ☀.txt")
        self.assertEqual(self.auth("PUT",u,b"some bytes")[0],201)
        self.assertEqual(self.auth("PUT",u,b"overwrite")[0],409)
        self.assertEqual(self.get(self.q("download","testfolder/hello ☀.txt"))[2],b"some bytes")
        self.assertEqual(self.auth("POST","/api/delete",{"path":"testfolder"})[0],409)
        self.assertEqual(self.auth("POST","/api/rename",{"path":"testfolder/hello ☀.txt","name":"renamed.txt"})[0],200)
        self.assertEqual(self.get(self.q("download","testfolder/renamed.txt"))[2],b"some bytes")
        self.assertEqual(self.auth("POST","/api/delete",{"path":"testfolder/renamed.txt"})[0],200)
        self.assertEqual(self.auth("POST","/api/delete",{"path":"testfolder"})[0],200)
    def test_media_ranges(self):
        route=self.q("preview","movie.mp4")
        st,h,b=self.get(route,{"Range":"bytes=2-5"})
        self.assertEqual((st,b),(206,b"2345"));self.assertEqual(h["Content-Range"],"bytes 2-5/10")
        self.assertEqual(self.get(route,{"Range":"bytes=-3"})[2],b"789")
        self.assertEqual(self.get(route,{"Range":"bytes=100-"})[0],416)
        self.assertEqual(self.get(self.q("preview","hidden.html"))[0],415)
        self.assertEqual(self.get(self.q("download","hidden.html"))[1]["Content-Type"],"application/octet-stream")
    def test_upload_limit_and_zero_bytes(self):
        self.assertEqual(self.auth("PUT",self.q("upload","big"),b"",{"Content-Length":str(11*1024**2)})[0],413)
        self.assertEqual(self.auth("PUT",self.q("upload","empty.txt"),b"")[0],201)
        self.assertEqual(self.get(self.q("download","empty.txt"))[2],b"")
    def test_incomplete_upload_cleanup(self):
        import io
        storage=self.http.storage
        with self.assertRaises(server.APIError):storage.upload("unfinished.txt",io.BytesIO(b"tiny"),100)
        self.assertFalse((self.root/"unfinished.txt").exists())
        self.assertFalse(any(x.name.startswith(".vcloud-upload-") for x in self.root.iterdir()))
    def test_logout(self):
        st,h,b=self.request("POST","/api/login",{"username":"vishal","password":"secure-demo-password"},{"X-VCloud-Request":"1"})
        c=h["Set-Cookie"].split(";")[0];token=json.loads(b)["csrf"]
        headers={"Cookie":c,"X-VCloud-Request":"1","X-CSRF-Token":token}
        self.assertEqual(self.request("POST","/api/logout",{},headers)[0],200)
        self.assertEqual(self.request("GET","/api/files",headers=headers)[0],401)

if __name__=="__main__":unittest.main()
