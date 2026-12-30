import sys
import os

if __name__ == "__main__":
    if "--mcp" in sys.argv:
        from core.obsidian_mcp_server import serve_stdio
        serve_stdio()
    elif "--settings" in sys.argv:
        from settings_app import main
        main()
    elif "--gui" in sys.argv:
        from ui.gui_pet import run_gui
        run_gui()
    else:
        from ui.tui_term import NativeTerminalTUI
        tui = NativeTerminalTUI()
        tui.run_loop()