"""Windows windowless entry point, with visible startup errors."""
import ctypes
import sys

sys.dont_write_bytecode = True

try:
    from server import main
    main()
except Exception as exc:
    if "--no-browser" in sys.argv:
        raise
    message = f"手记启动失败。\n\n{exc}"
    if isinstance(exc, ModuleNotFoundError):
        message += "\n\n请确认使用的 Python 环境已安装 markdown-it-py，并保留完整的手记程序目录。"
    ctypes.windll.user32.MessageBoxW(None, message, "对话手记", 0x10)
    sys.exit(1)
