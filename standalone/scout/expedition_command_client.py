"""Manual PC-only client for the opt-in standalone expedition command path."""
import argparse
from getpass import getpass
import http.client
import json

from expedition_commands import ACTIONS, PATH
from hud_comparison import validate_connection


def post(endpoint,token,body):
    port=validate_connection(endpoint,token)
    connection=http.client.HTTPConnection("127.0.0.1",port,timeout=6)
    try:
        connection.request("POST",PATH,body=json.dumps(body).encode("ascii"),headers={
            "Authorization":"Bearer "+token,"Content-Type":"application/json","Connection":"close"})
        result=connection.getresponse()
        raw=result.read(4097)
        if len(raw)>4096 or result.getheader("Content-Type","").split(";")[0]!="application/json":
            raise ValueError("Invalid response")
        data=json.loads(raw)
        if not isinstance(data,dict):
            raise ValueError("Invalid response")
        return result.status,data
    finally:
        connection.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint")
    parser.add_argument("action",choices=ACTIONS)
    args=parser.parse_args()
    token=getpass("Separate development command token: ")
    try:
        code,preview=post(args.endpoint,token,{"operation":"prepare","action":args.action})
        if (code!=200 or preview.get("ok") is not True or preview.get("historicalOnly") is not True
                or preview.get("reportingEnabled") is not False or preview.get("action")!=args.action):
            print("Preparation rejected. Refresh Scout and review the selected scope.")
            return 1
        print("LOCAL DEVELOPMENT ONLY:",args.action,preview.get("commander"),"·",preview.get("system"))
        if input("Execute this action? Type YES: ")!="YES":
            return 0
        code,result=post(args.endpoint,token,{"operation":"execute","permit":preview["permit"]})
        if code==200 and result.get("status")=="executed_local_development" and result.get("action")==args.action:
            print("Executed in standalone development Scout.")
            return 0
        print("Command not confirmed:",result.get("error","unknown"),"· Refresh state before any further action.")
        return 1
    except (OSError,ValueError,http.client.HTTPException,KeyError):
        print("Connection or outcome unavailable. Refresh state; do not retry automatically.")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
