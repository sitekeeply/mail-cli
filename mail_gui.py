"""Small Windows management window; does not connect to any mailbox."""
import os
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk

base=Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).parent
config=Path(os.environ.get("MAIL_CLI_CONFIG_DIR",Path.home()/".config"/"mail-cli"))
def main():
    root=tk.Tk()
    root.title("mail-cli")
    root.geometry("570x385")
    ico=base/"mail-cli.ico"
    if ico.exists():
        root.iconbitmap(str(ico))
    ttk.Label(root,text="mail-cli",font=("Segoe UI",19)).pack(pady=(16,4))
    ttk.Label(root,text=str(config),wraplength=530).pack(padx=12)
    box=tk.Text(root,height=11,wrap="word")
    box.pack(fill="both",expand=True,padx=12,pady=12)
    def show_help():
        cmd=[str(base/"mail-cli.exe")] if getattr(sys,"frozen",False) else [sys.executable,str(base/"mail_cli.py")]
        child=subprocess.run(cmd+["--help"],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=15,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        box.delete("1.0","end")
        box.insert("1.0",child.stdout or child.stderr)
    ttk.Button(root,text="Show available commands",command=show_help).pack(pady=4)
    def open_config():
        config.mkdir(parents=True,exist_ok=True)
        os.startfile(config)
    ttk.Button(root,text="Open local configuration folder",command=open_config).pack(pady=(0,12))
    show_help()
    root.mainloop()
if __name__=="__main__":
    main()
