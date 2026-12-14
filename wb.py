import ssl
import sys
from importlib.metadata import entry_points

original_wrap = ssl.SSLContext.wrap_socket

def relaxed_wrap(self, *args, **kwargs):
    self.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return original_wrap(self, *args, **kwargs)

ssl.SSLContext.wrap_socket = relaxed_wrap

main = next(iter(entry_points(group="console_scripts", name="waybackup"))).load()
sys.exit(main())