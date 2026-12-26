"""Read the desktop.cjs fixture with the mobile decoder and check both wire proofs."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

src=Path(__file__).resolve().parent
sys.path.insert(0,str(src.parents[1]))
from mobile_sync import Invitation,sha

def test(image):
    cache=Path(os.environ['LOCALAPPDATA'])/'ConversationNotebook'/'AndroidBuild'
    jdk=Path(os.environ['JAVA_HOME'])/'bin'
    with tempfile.TemporaryDirectory() as work:
        jar=cache/'zxing-core-3.5.3.jar'
        subprocess.run([jdk/'javac.exe','-cp',jar,'-encoding','UTF-8','-d',work,
                        src/'ReadCode.java',src.parent/'src'/'PairTicket.java'],check=True)
        ticket=Invitation('127.0.0.1')
        ticket.close()
        ticket.key='1'*64
        pin=sha(b'fixture cert')
        token_hash=sha(b'fixture token')
        reply=subprocess.check_output([jdk/'java.exe','-cp',str(jar)+os.pathsep+work,'local.shouji.ReadCode',
             image,pin,token_hash,ticket.proof('pc:'+pin+':'+token_hash)])
        assert ticket.verified_pin(reply.strip())==pin
        print('OK: desktop pixels -> mobile QR decoder, local-only addresses, expiry, two-way proof')

if __name__=='__main__':test(sys.argv[1])
