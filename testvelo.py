import pymem
import pymem.process
import time
import struct
import ctypes
import threading
import math
import tkinter as tk
from tkinter import font as tkfont

# Windows API constants for window management
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
WS_EX_TRANSPARENT = 0x20
LWA_ALPHA = 0x2
PAGE_EXECUTE_READWRITE = 0x40

class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_uint64),
        ("AllocationBase", ctypes.c_uint64),
        ("AllocationProtect", ctypes.c_uint32),
        ("PartitionId", ctypes.c_uint16),
        ("RegionSize", ctypes.c_uint64),
        ("State", ctypes.c_uint32),
        ("Protect", ctypes.c_uint32),
        ("Type", ctypes.c_uint32)
    ]

def list_memory_regions(pm):
    kernel32 = ctypes.windll.kernel32
    addr = 0
    mbi = MEMORY_BASIC_INFORMATION()
    regions = []
    while kernel32.VirtualQueryEx(pm.process_handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)) > 0:
        class Region:
            def __init__(self, base, size, state, protect):
                self.BaseAddress = base
                self.RegionSize = size
                self.State = state
                self.Protect = protect
        regions.append(Region(mbi.BaseAddress, mbi.RegionSize, mbi.State, mbi.Protect))
        addr = mbi.BaseAddress + mbi.RegionSize
    return regions

class VelocityHUD:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Brawlhalla VelHUD")
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.attributes('-alpha', 0.94)
        self.root.configure(bg="#0E0E10")
        
        # Geometry setup
        self.root.geometry("480x250+40+40")
        
        self._drag_x = 0
        self._drag_y = 0
        
        self.setup_fonts()
        self.setup_ui()
        
        self.initialized = False
        self.pm = None
        self.air_base = 0
        self.codecave_addr = None
        
        # Hotkey to close
        self.root.bind("<F10>", lambda e: self.root_close())
        self.root.bind("<Escape>", lambda e: self.root_close())
        
        self.init_thread = threading.Thread(target=self.init_pymem, daemon=True)
        self.init_thread.start()
        
        self.update()
        
    def setup_fonts(self):
        self.font_title = tkfont.Font(family="Consolas", size=9, weight="bold")
        self.font_header = tkfont.Font(family="Consolas", size=11, weight="bold")
        self.font_main = tkfont.Font(family="Consolas", size=13, weight="bold")
        self.font_small = tkfont.Font(family="Consolas", size=9)
        self.font_bold_small = tkfont.Font(family="Consolas", size=9, weight="bold")

    def setup_ui(self):
        # Draggable header bar
        self.title_bar = tk.Frame(self.root, bg="#18181B", height=28, cursor="fleur")
        self.title_bar.pack(fill="x", side="top")
        
        self.title_bar.bind("<ButtonPress-1>", self.start_move)
        self.title_bar.bind("<ButtonRelease-1>", self.stop_move)
        self.title_bar.bind("<B1-Motion>", self.on_move)
        
        tk.Label(self.title_bar, text="BRAWLHALLA VELOCITY OVERLAY", font=self.font_title,
                 fg="#00E5FF", bg="#18181B").pack(side="left", padx=10)
                 
        tk.Label(self.title_bar, text="[F10] Fermer", font=self.font_bold_small,
                 fg="#71717A", bg="#18181B").pack(side="right", padx=10)
                 
        # Main layout frame
        self.main_frame = tk.Frame(self.root, bg="#0E0E10", padx=10, pady=8)
        self.main_frame.pack(fill="both", expand=True)
        
        self.grid_frame = tk.Frame(self.main_frame, bg="#0E0E10")
        self.grid_frame.pack(fill="both", expand=True)
        
        # Left Panel: Local Player (Cyan)
        self.p_local = tk.LabelFrame(self.grid_frame, text=" JOUEUR LOCAL ", font=self.font_bold_small,
                                     fg="#00E5FF", bg="#18181B", bd=1, relief="solid")
        self.p_local.grid(row=0, column=0, padx=(0, 5), sticky="nsew")
        
        self.lbl_l_pos = tk.Label(self.p_local, text="X: 0.00 | Y: 0.00", font=self.font_small, fg="#A1A1AA", bg="#18181B")
        self.lbl_l_pos.pack(anchor="w", padx=8, pady=(8, 4))
        
        self.l_vel_frame = tk.Frame(self.p_local, bg="#27272A", padx=6, pady=6)
        self.l_vel_frame.pack(fill="x", padx=8, pady=4)
        
        self.lbl_l_vel = tk.Label(self.l_vel_frame, text="VX: +0.00\nVY: +0.00", font=self.font_main, fg="#00E5FF", bg="#27272A", justify="left")
        self.lbl_l_vel.pack(anchor="w")
        
        self.lbl_l_speed = tk.Label(self.p_local, text="Vitesse: 0.00 u/s", font=self.font_bold_small, fg="#22C55E", bg="#18181B")
        self.lbl_l_speed.pack(anchor="w", padx=8, pady=(4, 8))
        
        # Right Panel: Opponent/Bot (Neon Pink)
        self.p_enemy = tk.LabelFrame(self.grid_frame, text=" ADVERSAIRE / BOT ", font=self.font_bold_small,
                                     fg="#F43F5E", bg="#18181B", bd=1, relief="solid")
        self.p_enemy.grid(row=0, column=1, padx=(5, 0), sticky="nsew")
        
        self.lbl_e_pos = tk.Label(self.p_enemy, text="X: 0.00 | Y: 0.00", font=self.font_small, fg="#A1A1AA", bg="#18181B")
        self.lbl_e_pos.pack(anchor="w", padx=8, pady=(8, 4))
        
        self.e_vel_frame = tk.Frame(self.p_enemy, bg="#27272A", padx=6, pady=6)
        self.e_vel_frame.pack(fill="x", padx=8, pady=4)
        
        self.lbl_e_vel = tk.Label(self.e_vel_frame, text="VX: +0.00\nVY: +0.00", font=self.font_main, fg="#F43F5E", bg="#27272A", justify="left")
        self.lbl_e_vel.pack(anchor="w")
        
        self.lbl_e_speed = tk.Label(self.p_enemy, text="Vitesse: 0.00 u/s", font=self.font_bold_small, fg="#22C55E", bg="#18181B")
        self.lbl_e_speed.pack(anchor="w", padx=8, pady=(4, 8))
        
        self.grid_frame.grid_columnconfigure(0, weight=1)
        self.grid_frame.grid_columnconfigure(1, weight=1)
        
        # Bottom Status Bar
        self.lbl_status = tk.Label(self.main_frame, text="Initialisation...", font=self.font_small, fg="#E4E4E7", bg="#0E0E10")
        self.lbl_status.pack(anchor="w", pady=(8, 0))

    def start_move(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def stop_move(self, event):
        self._drag_x = None
        self._drag_y = None

    def on_move(self, event):
        dx = event.x - self._drag_x
        dy = event.y - self._drag_y
        x = self.root.winfo_x() + dx
        y = self.root.winfo_y() + dy
        self.root.geometry(f"+{x}+{y}")

    def init_pymem(self):
        while not self.initialized:
            try:
                self.pm = pymem.Pymem("Brawlhalla.exe")
                air = pymem.process.module_from_name(self.pm.process_handle, "Adobe AIR.dll")
                self.air_base = air.lpBaseOfDll
                
                # Scan for JIT codecave
                pattern = b"\x48\x89\x05\x1D\x00\x00\x00"
                for region in list_memory_regions(self.pm):
                    if region.State == 0x1000 and region.Protect == 0x40:
                        try:
                            data = self.pm.read_bytes(region.BaseAddress, region.RegionSize)
                            if pattern in data:
                                idx = data.find(pattern)
                                potential_addr = region.BaseAddress + idx
                                if b"\xF2\x0F\x11\x80\x40\x01\x00\x00" in data[idx:idx+20]:
                                    self.codecave_addr = potential_addr
                                    break
                        except:
                            continue
                            
                if not self.codecave_addr:
                    self.lbl_status.config(text="Recherche du hook (lance test_v2.py)...", fg="#F59E0B")
                    time.sleep(1.0)
                    continue
                    
                self.lbl_status.config(text="HUD Connecté & Actif !", fg="#22C55E")
                self.initialized = True
            except Exception as e:
                self.lbl_status.config(text=f"Recherche de Brawlhalla...", fg="#EF4444")
                time.sleep(1.0)

    def resolve_local_entity(self):
        # CE pointer scan path: [[[["Adobe AIR.dll" + 0x1210090] + 0x18] + 0xC78] + 0x188]
        try:
            val = self.pm.read_longlong(self.air_base + 0x1210090)
            val = self.pm.read_longlong(val + 0x18)
            val = self.pm.read_longlong(val + 0xC78)
            val = self.pm.read_longlong(val + 0x188)
            return val
        except:
            return 0

    def update(self):
        if not self.initialized:
            self.root.after(20, self.update)
            return
            
        try:
            # 1. Update Local Player (Static CE Pointerscan)
            local_ent = self.resolve_local_entity()
            if local_ent > 0x10000:
                try:
                    # Offsets from the verified pointer scan
                    lx = self.pm.read_double(local_ent + 0x1B0)
                    ly = self.pm.read_double(local_ent + 0x1A8)
                    lvx = self.pm.read_double(local_ent + 0x218)
                    lvy = self.pm.read_double(local_ent + 0x1A0)
                    lspeed = math.sqrt(lvx*lvx + lvy*lvy)
                    
                    self.lbl_l_pos.config(text=f"X: {lx:.2f} | Y: {ly:.2f}", fg="#A1A1AA")
                    self.lbl_l_vel.config(text=f"VX: {lvx:+7.2f}\nVY: {lvy:+7.2f}")
                    self.lbl_l_speed.config(text=f"Vitesse: {lspeed:.2f} u/s", fg="#22C55E")
                except:
                    pass
            else:
                self.lbl_l_pos.config(text="X: 0.00 | Y: 0.00", fg="#52525B")
                self.lbl_l_vel.config(text="VX: +0.00\nVY: +0.00")
                self.lbl_l_speed.config(text="Vitesse: 0.00 u/s", fg="#52525B")
                
            # 2. Update Enemy/Bot Player (Hook JIT)
            var_addr = self.codecave_addr + 36
            enemy_phys = self.pm.read_longlong(var_addr)
            if enemy_phys > 0x10000:
                try:
                    ex = self.pm.read_double(enemy_phys + 0x140)
                    ey = self.pm.read_double(enemy_phys + 0x138)
                    evx = self.pm.read_double(enemy_phys + 0x150)
                    evy = self.pm.read_double(enemy_phys + 0x158)
                    espeed = math.sqrt(evx*evx + evy*evy)
                    
                    self.lbl_e_pos.config(text=f"X: {ex:.2f} | Y: {ey:.2f}", fg="#A1A1AA")
                    self.lbl_e_vel.config(text=f"VX: {evx:+7.2f}\nVY: {evy:+7.2f}")
                    self.lbl_e_speed.config(text=f"Vitesse: {espeed:.2f} u/s", fg="#22C55E")
                except:
                    pass
            else:
                self.lbl_e_pos.config(text="X: 0.00 | Y: 0.00", fg="#52525B")
                self.lbl_e_vel.config(text="VX: +0.00\nVY: +0.00")
                self.lbl_e_speed.config(text="Vitesse: 0.00 u/s", fg="#52525B")
                
        except Exception as e:
            self.lbl_status.config(text=f"Reconnexion... ({e})", fg="#EF4444")
            self.initialized = False
            
        self.root.after(20, self.update)

    def root_close(self):
        self.root.destroy()

if __name__ == "__main__":
    hud = VelocityHUD()
    hud.root.mainloop()