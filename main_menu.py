import sys
import os
import tkinter as tk
from tkinter import messagebox

# Add the project root to sys.path so every module resolves under a single "toolkit.*" name.
# Do not also add the toolkit/ directory: that made "windows.x" and "toolkit.windows.x"
# both importable, loading each module twice as two unrelated objects.
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

def main():
    try:
        import customtkinter  # noqa: F401  (import is the availability check)
    except ImportError:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Missing Dependency", "CustomTkinter is not installed.\nPlease run: pip install customtkinter")
        return

    try:
        from toolkit.windows.dashboard_window import DashboardWindow
    except ImportError as e:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Import Error", f"Failed to import Dashboard:\n{e}")
        return

    try:
        app = DashboardWindow()
        app.mainloop()
    except Exception as e:
        messagebox.showerror("Runtime Error", f"An error occurred:\n{e}")

if __name__ == "__main__":
    main()
