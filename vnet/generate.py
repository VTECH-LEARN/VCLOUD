#!/usr/bin/env python3
"""Generate a private, split-tunnel WireGuard hub network. Requires wg CLI."""
import argparse
import os
import re
import subprocess
from pathlib import Path

def run_wg(*args, data=None):
    return subprocess.run(["wg",*args],input=data,text=True,check=True,capture_output=True).stdout.strip()
def keypair():
    private=run_wg("genkey")
    public=run_wg("pubkey",data=private+"\n")
    return private,public
def write(directory,name,content):
    fd=os.open(directory/name,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f:f.write(content)
def main():
    p=argparse.ArgumentParser(description="Generate VNet WireGuard configs. Keep private keys secret.")
    p.add_argument("--endpoint",required=True,help="Public IPv4 address or DNS hostname of your Linux hub")
    p.add_argument("--port",type=int,default=51820)
    p.add_argument("--direct",action="store_true",help="Use the Mac as the WireGuard endpoint (requires reachable home IPv4 + UDP port forwarding)")
    p.add_argument("--output",default="vnet-private")
    p.add_argument("--app-port",type=int,default=8787)
    p.add_argument("--extra-client",action="append",default=[],help="Additional client name, e.g. windows")
    a=p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}",a.endpoint):p.error("Use a DNS hostname or IPv4 address (no port or scheme).")
    if not 1<=a.port<=65535 or not 1<=a.app_port<=65535:p.error("Invalid port.")
    names=["mac","iphone"]+a.extra_client
    if len(names)>20 or len(set(names))!=len(names) or any(not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,19}",n) or n in ("hub","vnet0") for n in names):p.error("Use unique client names; maximum 20.")
    keys={}
    try:
        for name in ["hub"]+names:keys[name]=keypair()
    except (FileNotFoundError,subprocess.CalledProcessError):p.error("WireGuard CLI 'wg' required (on Mac: brew install wireguard-tools).")
    output=Path(a.output).expanduser().resolve()
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    if a.direct:
        ips={name:f"10.77.0.{i+2}" for i,name in enumerate(names)}
        conf=f"[Interface]\nPrivateKey = {keys['mac'][0]}\nAddress = {ips['mac']}/32\nListenPort = {a.port}\n"
        for name in names[1:]:
            conf+=f"\n# {name}\n[Peer]\nPublicKey = {keys[name][1]}\nAllowedIPs = {ips[name]}/32\n"
        write(output,"mac.conf",conf)
        for name in names[1:]:
            conf=f"[Interface]\nPrivateKey = {keys[name][0]}\nAddress = {ips[name]}/32\n\n[Peer]\nPublicKey = {keys['mac'][1]}\nEndpoint = {a.endpoint}:{a.port}\nAllowedIPs = {ips['mac']}/32\nPersistentKeepalive = 25\n"
            write(output,name+".conf",conf)
        print("Generated direct-mode configurations in",output)
        print("Forward only UDP",a.port,"on your home router to the Mac; do not forward VCloud HTTP or SMB.")
        print(f"Connect to VCloud via {ips['mac']}:{a.app_port} after activating the tunnels.")
        return
    hub="10.77.0.1"
    ips={name:f"10.77.0.{i+2}" for i,name in enumerate(names)}
    # The forwarding rules allow only TCP file-server traffic to the Mac plus established replies.
    # Apply at the beginning of FORWARD, matching only traffic arriving on the VNet interface.
    setup=(
        "iptables -N VCLOUD_VNET; "
        "iptables -A VCLOUD_VNET -i %i -o %i -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT; "
        f"iptables -A VCLOUD_VNET -i %i -o %i -d {ips['mac']}/32 -p tcp --dport {a.app_port} -m conntrack --ctstate NEW -j ACCEPT; "
        "iptables -A VCLOUD_VNET -j DROP; iptables -I FORWARD 1 -i %i -j VCLOUD_VNET"
    )
    teardown="iptables -D FORWARD -i %i -j VCLOUD_VNET; iptables -F VCLOUD_VNET; iptables -X VCLOUD_VNET"
    conf=f"[Interface]\nPrivateKey = {keys['hub'][0]}\nAddress = {hub}/24\nListenPort = {a.port}\nPostUp = {setup}\nPostDown = {teardown}\n"
    for name in names:
        conf+=f"\n# {name}\n[Peer]\nPublicKey = {keys[name][1]}\nAllowedIPs = {ips[name]}/32\n"
    write(output,"vnet0.conf",conf)
    for name in names:
        # Only VNet addresses go into tunnel; other traffic uses existing Internet connection.
        allowed=(", ".join([hub+"/32"]+[ips[n]+"/32" for n in names if n!="mac"])) if name=="mac" else hub+"/32, "+ips["mac"]+"/32"
        conf=f"[Interface]\nPrivateKey = {keys[name][0]}\nAddress = {ips[name]}/32\n\n[Peer]\nPublicKey = {keys['hub'][1]}\nEndpoint = {a.endpoint}:{a.port}\nAllowedIPs = {allowed}\nPersistentKeepalive = 25\n"
        write(output,name+".conf",conf)
    print("Generated private configurations in",output)
    print("Transfer vnet0.conf ONLY to your hub; import the corresponding config on each client.")
    print(f"VCloud server IP: {ips['mac']} | port: {a.app_port}")
    print("Do not upload, share, or commit these files. Backup securely; they contain private keys.")
if __name__=="__main__":main()
