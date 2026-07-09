import pymem
import pymem.process
import time
import math
import tkinter as tk
from tkinter import font as tkfont
import threading
import ctypes
from ctypes import wintypes
import struct
import re

# SendInput Windows API for fast key simulation
user32 = ctypes.windll.user32

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_ulonglong)
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("ki", KEYBDINPUT)
    ]

def send_key_fast(vk_code, press=True):
    flags = 0 if press else KEYEVENTF_KEYUP
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.ki = KEYBDINPUT(wVk=vk_code, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

# Keys
VK_SPACE = 0x20
VK_A = 0x41  # Left
VK_D = 0x44  # Right
VK_C = 0x43  # Light attack

# Mappings for presentation
WEAPON_TYPES = {
    1: "Sans arme", 3: "Épée", 4: "Marteau", 5: "Lance fusée", 6: "Pistolets",
    7: "Lance", 8: "Katars", 9: "Hache", 10: "Arc", 11: "Gantelets",
    12: "Faux", 13: "Canon", 14: "Orbe", 16: "Grande épée", 18: "Bottes",
    19: "Chakram"
}

LEGENDS = {
    3: "Bödvar", 4: "Cassidy", 5: "Orion", 6: "Gnash", 7: "Vraxx",
    8: "Gala", 9: "Sir Roland", 10: "Scarlet", 11: "Thatch", 12: "Ada",
    13: "Sentinel", 14: "Lucien", 15: "Teros", 16: "Brynn", 17: "Asuri",
    18: "Barraza", 19: "Ember", 20: "Koji", 21: "Ulgrim", 22: "Diana",
    23: "Jhala", 25: "Kor", 26: "Wu Shang", 27: "Val", 28: "Ragnir",
    29: "Cross", 30: "Mirage", 31: "Nix", 32: "Mordex", 33: "Yumiko",
    34: "Artemis", 35: "Caspian", 36: "Sidra", 37: "Xull", 39: "Kaya",
    40: "Isaiah", 41: "Jiro", 42: "Lin Fei", 43: "Zariel", 44: "Rayman",
    45: "Dusk", 46: "Fait", 47: "Thor", 48: "Petra", 49: "Vector",
    50: "Volkov", 51: "Onyx", 52: "Jaeyun", 53: "Mako", 54: "Magyar",
    55: "Reno", 56: "Munin", 57: "Arcadia", 58: "Ezio", 59: "Tezca",
    60: "Thea", 61: "Red Raptor", 62: "Loki", 63: "Seven", 64: "Vivi",
    65: "Imugi", 66: "King"
}

LEVELS = {
    3: "Brawlhaven (Petit)",
    4: "Twilight Grove",
    8: "Kings Pass",
    10: "Shipwreck Cove",
    19: "Miami Dome",
    21: "The Great Hall (Petit)",
    28: "Demon Island",
    33: "Crystal Temple"
}

PAGE_EXECUTE_READWRITE = 0x40

class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_uint64),
        ("AllocationBase", ctypes.c_uint64),
        ("AllocationProtect", wintypes.DWORD),
        ("PartitionId", wintypes.WORD),
        ("RegionSize", ctypes.c_uint64),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD)
    ]

class BrawlhallaOverlayV2:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Brawlhalla HUD V2")
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.attributes('-alpha', 0.92)
        self.root.configure(bg="#121212")
        
        # Dimensions adjusted for modern layout
        self.root.geometry("520x400+30+30")
        
        # Drag coordinates
        self._drag_x = 0
        self._drag_y = 0
        
        self.setup_fonts()
        self.setup_ui()
        
        # Connection status
        self.initialized = False
        self.status_msg = "Recherche de Brawlhalla..."
        self.lbl_status.config(text=self.status_msg, fg="#FFC107")
        
        # Entity tracking
        self.captured_entities = {} # phys_ptr -> dict details
        
        # State machine
        self.prev_local_is_dashing = 0
        self.last_dodge_time = 0
        self.dodge_start_time = 0
        self.start_x = 0
        self.start_y = 0
        self.state = "IDLE"
        self.detected_direction = "Libre"
        self.auto_enabled = False
        
        self.target_addr = None
        self.codecave_addr = None
        
        # Background attachment
        self.init_thread = threading.Thread(target=self.init_pymem, daemon=True)
        self.init_thread.start()
        
        # Event binds
        self.root.bind("<F10>", lambda e: self.root_close())
        self.root.bind("<F9>", lambda e: self.toggle_auto())
        self.root.protocol("WM_DELETE_WINDOW", self.root_close)
        
        # Update thread loop
        self.update()
        self.root.mainloop()

    def setup_fonts(self):
        self.font_title = tkfont.Font(family="Consolas", size=10, weight="bold")
        self.font_header = tkfont.Font(family="Consolas", size=12, weight="bold")
        self.font_main = tkfont.Font(family="Consolas", size=13, weight="bold")
        self.font_small = tkfont.Font(family="Consolas", size=9)
        self.font_bold_small = tkfont.Font(family="Consolas", size=9, weight="bold")

    def setup_ui(self):
        # Draggable header bar
        self.title_bar = tk.Frame(self.root, bg="#1E1E1E", height=32, cursor="fleur")
        self.title_bar.pack(fill="x", side="top")
        
        self.title_bar.bind("<ButtonPress-1>", self.start_move)
        self.title_bar.bind("<ButtonRelease-1>", self.stop_move)
        self.title_bar.bind("<B1-Motion>", self.on_move)
        
        tk.Label(self.title_bar, text="BRAWLHALLA HUD V2 (DÉTAILLÉ)", font=self.font_title,
                 fg="#00E5FF", bg="#1E1E1E").pack(side="left", padx=10)
                 
        tk.Label(self.title_bar, text="[F10] Fermer", font=self.font_bold_small,
                 fg="#888888", bg="#1E1E1E").pack(side="right", padx=10)
                 
        # Main UI layout frame
        self.main_frame = tk.Frame(self.root, bg="#121212", padx=12, pady=10)
        self.main_frame.pack(fill="both", expand=True)
        
        # Player Columns Frame
        self.grid_frame = tk.Frame(self.main_frame, bg="#121212")
        self.grid_frame.pack(fill="x", expand=False)
        
        # Column 0: Player 1 Card
        self.p1_frame = tk.LabelFrame(self.grid_frame, text=" Joueur A ", font=self.font_bold_small,
                                      fg="#E0E0E0", bg="#181818", bd=1, relief="solid")
        self.p1_frame.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
        
        self.lbl_p1_role = tk.Label(self.p1_frame, text="Attente...", font=self.font_bold_small, fg="#888888", bg="#181818")
        self.lbl_p1_role.pack(anchor="w", padx=6, pady=(4,2))
        
        self.lbl_p1_name = tk.Label(self.p1_frame, text="Non détecté", font=self.font_small, fg="#FFFFFF", bg="#181818")
        self.lbl_p1_name.pack(anchor="w", padx=6, pady=2)
        
        self.lbl_p1_pos = tk.Label(self.p1_frame, text="X: 0.00 | Y: 0.00", font=self.font_small, fg="#AAAAAA", bg="#181818")
        self.lbl_p1_pos.pack(anchor="w", padx=6, pady=2)
        
        # Highlighted Velocity Section for P1
        self.p1_vel_frame = tk.Frame(self.p1_frame, bg="#202020", padx=4, pady=4)
        self.p1_vel_frame.pack(fill="x", padx=6, pady=4)
        self.lbl_p1_vel = tk.Label(self.p1_vel_frame, text="VX: +0.00 | VY: +0.00", font=self.font_bold_small, fg="#00E5FF", bg="#202020")
        self.lbl_p1_vel.pack(anchor="w")
        self.lbl_p1_speed = tk.Label(self.p1_vel_frame, text="Vitesse: 0.00 u/s", font=self.font_small, fg="#00FF00", bg="#202020")
        self.lbl_p1_speed.pack(anchor="w")
        
        self.lbl_p1_state = tk.Label(self.p1_frame, text="Dégâts: 0.0% | Vies: 0", font=self.font_small, fg="#AAAAAA", bg="#181818")
        self.lbl_p1_state.pack(anchor="w", padx=6, pady=2)
        
        self.lbl_p1_status = tk.Label(self.p1_frame, text="Sauts: 0/3 | Sol | Droite", font=self.font_small, fg="#AAAAAA", bg="#181818")
        self.lbl_p1_status.pack(anchor="w", padx=6, pady=2)
        
        self.lbl_p1_dash = tk.Label(self.p1_frame, text="Dash CD: Libre", font=self.font_small, fg="#00FF00", bg="#181818")
        self.lbl_p1_dash.pack(anchor="w", padx=6, pady=(2,4))

        # Column 1: Player 2 Card
        self.p2_frame = tk.LabelFrame(self.grid_frame, text=" Joueur B ", font=self.font_bold_small,
                                      fg="#E0E0E0", bg="#181818", bd=1, relief="solid")
        self.p2_frame.grid(row=0, column=1, padx=(6, 0), sticky="nsew")
        
        self.lbl_p2_role = tk.Label(self.p2_frame, text="Attente...", font=self.font_bold_small, fg="#888888", bg="#181818")
        self.lbl_p2_role.pack(anchor="w", padx=6, pady=(4,2))
        
        self.lbl_p2_name = tk.Label(self.p2_frame, text="Non détecté", font=self.font_small, fg="#FFFFFF", bg="#181818")
        self.lbl_p2_name.pack(anchor="w", padx=6, pady=2)
        
        self.lbl_p2_pos = tk.Label(self.p2_frame, text="X: 0.00 | Y: 0.00", font=self.font_small, fg="#AAAAAA", bg="#181818")
        self.lbl_p2_pos.pack(anchor="w", padx=6, pady=2)
        
        # Highlighted Velocity Section for P2
        self.p2_vel_frame = tk.Frame(self.p2_frame, bg="#202020", padx=4, pady=4)
        self.p2_vel_frame.pack(fill="x", padx=6, pady=4)
        self.lbl_p2_vel = tk.Label(self.p2_vel_frame, text="VX: +0.00 | VY: +0.00", font=self.font_bold_small, fg="#00E5FF", bg="#202020")
        self.lbl_p2_vel.pack(anchor="w")
        self.lbl_p2_speed = tk.Label(self.p2_vel_frame, text="Vitesse: 0.00 u/s", font=self.font_small, fg="#00FF00", bg="#202020")
        self.lbl_p2_speed.pack(anchor="w")
        
        self.lbl_p2_state = tk.Label(self.p2_frame, text="Dégâts: 0.0% | Vies: 0", font=self.font_small, fg="#AAAAAA", bg="#181818")
        self.lbl_p2_state.pack(anchor="w", padx=6, pady=2)
        
        self.lbl_p2_status = tk.Label(self.p2_frame, text="Sauts: 0/3 | Sol | Droite", font=self.font_small, fg="#AAAAAA", bg="#181818")
        self.lbl_p2_status.pack(anchor="w", padx=6, pady=2)
        
        self.lbl_p2_dash = tk.Label(self.p2_frame, text="Dash CD: Libre", font=self.font_small, fg="#00FF00", bg="#181818")
        self.lbl_p2_dash.pack(anchor="w", padx=6, pady=(2,4))

        self.grid_frame.grid_columnconfigure(0, weight=1)
        self.grid_frame.grid_columnconfigure(1, weight=1)
        
        # Middle Action center (dodge detector)
        self.action_frame = tk.Frame(self.main_frame, bg="#1E1E1E", bd=1, relief="solid", pady=6, padx=8)
        self.action_frame.pack(fill="x", pady=8)
        
        self.lbl_dodge = tk.Label(self.action_frame, text="En attente de combat...", font=self.font_header, fg="#00E5FF", bg="#1E1E1E")
        self.lbl_dodge.pack(anchor="center")

        # Bottom status bar
        self.meta_frame = tk.Frame(self.main_frame, bg="#121212")
        self.meta_frame.pack(fill="x", side="bottom")
        
        self.lbl_level = tk.Label(self.meta_frame, text="Map: En attente...", font=self.font_small, fg="#777777", bg="#121212")
        self.lbl_level.pack(anchor="w")
        
        self.lbl_camera = tk.Label(self.meta_frame, text="Cam: Non connecté", font=self.font_small, fg="#777777", bg="#121212")
        self.lbl_camera.pack(anchor="w")
        
        self.lbl_status = tk.Label(self.meta_frame, text="Statut: -", font=self.font_bold_small, fg="#888888", bg="#121212")
        self.lbl_status.pack(anchor="w", pady=(4,0))
        
        self.lbl_controls = tk.Label(self.meta_frame, text="[F9] Toggle Auto-Input: OFF", 
                                     font=self.font_bold_small, fg="#555555", bg="#121212")
        self.lbl_controls.pack(anchor="w", pady=(4,0))

    # Move window binding functions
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

    def toggle_auto(self):
        self.auto_enabled = not self.auto_enabled
        status = "ON" if self.auto_enabled else "OFF"
        color = "#00FF00" if self.auto_enabled else "#FF1744"
        self.lbl_controls.config(text=f"[F9] Toggle Auto-Input: {status}", fg=color)
        print(f"Auto-follow: {status}")

    def find_target_aob(self):
        pattern = re.compile(b"\xF2\x0F\x11\x80(....)\x48\x8B\x88(....)", re.DOTALL)
        kernel32 = ctypes.windll.kernel32
        addr = 0
        mbi = MEMORY_BASIC_INFORMATION()
        
        while kernel32.VirtualQueryEx(self.pm.process_handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)) > 0:
            if mbi.State == 0x1000 and not (mbi.Protect & 0x100) and not (mbi.Protect & 0x01):
                if mbi.Protect & (0x02 | 0x04 | 0x08 | 0x10 | 0x20 | 0x40 | 0x80):
                    try:
                        content = self.pm.read_bytes(mbi.BaseAddress, mbi.RegionSize)
                        for match in pattern.finditer(content):
                            off1 = int.from_bytes(match.group(1), byteorder='little')
                            off2 = int.from_bytes(match.group(2), byteorder='little')
                            if 0x100 <= off1 <= 0x200 and off2 == 0xC0:
                                return mbi.BaseAddress + match.start()
                    except:
                        pass
            addr = mbi.BaseAddress + mbi.RegionSize
        return None

    def init_pymem(self):
        while not self.initialized:
            try:
                self.pm = pymem.Pymem("Brawlhalla.exe")
                self.air = pymem.process.module_from_name(self.pm.process_handle, "Adobe AIR.dll")
                self.air_base = self.air.lpBaseOfDll
                
                self.status_msg = "Recherche de la signature AOB..."
                self.lbl_status.config(text=self.status_msg, fg="#FFC107")
                
                self.target_addr = self.find_target_aob()
                if not self.target_addr:
                    self.status_msg = "Signature AOB non trouvée. Réessayer..."
                    self.lbl_status.config(text=self.status_msg, fg="#FF1744")
                    time.sleep(1.0)
                    continue
                
                # Allocate memory for hook
                self.codecave_addr = self.pm.allocate(100)
                
                # Assembly detour structure
                ret_addr = self.target_addr + 15
                shellcode = bytearray(b"\x48\x89\x05\x1D\x00\x00\x00")
                shellcode += b"\xF2\x0F\x11\x80\x40\x01\x00\x00"
                shellcode += b"\x48\x8B\x88\xC0\x00\x00\x00"
                shellcode += b"\xFF\x25\x00\x00\x00\x00" + struct.pack("<Q", ret_addr)
                shellcode += b"\x00\x00\x00\x00\x00\x00\x00\x00"
                
                self.pm.write_bytes(self.codecave_addr, bytes(shellcode), len(shellcode))
                
                # Write detour hook to memory
                hook_bytes = bytearray(b"\xFF\x25\x00\x00\x00\x00" + struct.pack("<Q", self.codecave_addr))
                hook_bytes += b"\x90"
                
                old_protect = ctypes.c_ulong()
                ctypes.windll.kernel32.VirtualProtectEx(
                    self.pm.process_handle,
                    ctypes.c_void_p(self.target_addr),
                    ctypes.c_size_t(15),
                    PAGE_EXECUTE_READWRITE,
                    ctypes.byref(old_protect)
                )
                
                self.pm.write_bytes(self.target_addr, bytes(hook_bytes), len(hook_bytes))
                
                ctypes.windll.kernel32.VirtualProtectEx(
                    self.pm.process_handle,
                    ctypes.c_void_p(self.target_addr),
                    ctypes.c_size_t(15),
                    old_protect,
                    ctypes.byref(old_protect)
                )
                
                self.status_msg = "Hook connecté!"
                self.lbl_status.config(text=self.status_msg, fg="#00FF00")
                self.initialized = True
            except Exception as e:
                self.status_msg = f"Reconnexion... ({e})"
                self.lbl_status.config(text=self.status_msg, fg="#FF1744")
                time.sleep(1.0)

    def read_weapon(self, phys_ptr):
        try:
            weapon_obj = self.pm.read_longlong(phys_ptr + 0xC8)
            if weapon_obj == 0:
                return "Sans arme"
            wtype_obj = self.pm.read_longlong(weapon_obj + 0x48)
            if wtype_obj == 0:
                return "Sans arme"
            wtype_id = self.pm.read_int(wtype_obj + 0xB4)
            return WEAPON_TYPES.get(wtype_id, f"Arme {wtype_id}")
        except:
            return "Inconnu"

    def read_legend(self, ent_ptr):
        try:
            legend_ptr = self.pm.read_longlong(ent_ptr + 0x3E8)
            if legend_ptr == 0:
                return "Inconnu"
            legend_id = self.pm.read_int(legend_ptr + 0x48)
            return LEGENDS.get(legend_id, f"Legend {legend_id}")
        except:
            return "Inconnu"

    def get_direction_8way(self, dx, dy):
        abs_dx = abs(dx)
        abs_dy = abs(dy)
        magnitude = math.sqrt(dx*dx + dy*dy)
        
        if magnitude < 0.025:
            return "Neutre"
        
        if abs_dx > 0.015 and abs_dy > 0.015:
            if dx > 0 and dy > 0:
                return "Bas-Droite"
            elif dx > 0 and dy < 0:
                return "Haut-Droite"
            elif dx < 0 and dy > 0:
                return "Bas-Gauche"
            else:
                return "Haut-Gauche"
        
        elif abs_dx > 0.025 and abs_dy < 0.02:
            return "Droite" if dx > 0 else "Gauche"
        elif abs_dy > 0.025 and abs_dx < 0.02:
            return "Bas" if dy > 0 else "Haut"
        
        elif abs_dx > abs_dy:
            return "Droite" if dx > 0 else "Gauche"
        else:
            return "Bas" if dy > 0 else "Haut"

    def execute_follow_up(self, direction, enemy_facing):
        if not self.auto_enabled:
            return
        
        DELAY_BETWEEN_KEYS = 0.02
        DELAY_DOUBLE_JUMP = 0.08
        DELAY_JUMP_TO_DODGE = 0.05
        
        def send(vk, up=False):
            flags = KEYEVENTF_KEYUP if up else 0
            inp = INPUT()
            inp.type = INPUT_KEYBOARD
            inp.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        
        try:
            # Double Jump Sequence
            send(VK_SPACE)
            time.sleep(DELAY_BETWEEN_KEYS)
            send(VK_SPACE, True)
            
            time.sleep(DELAY_DOUBLE_JUMP)
            
            send(VK_SPACE)
            time.sleep(DELAY_BETWEEN_KEYS)
            send(VK_SPACE, True)
            
            time.sleep(DELAY_JUMP_TO_DODGE)
            
            send(VK_D)
            time.sleep(0.01)
            send(VK_C)
            
            time.sleep(DELAY_BETWEEN_KEYS)
            send(VK_C, True)
            time.sleep(0.01)
            send(VK_D, True)
        except Exception as e:
            print(f"Simulation Error: {e}")

    def read_camera(self):
        try:
            addr = self.air_base + 0x120E728
            addr = self.pm.read_longlong(addr)
            addr = self.pm.read_longlong(addr + 0x1F8)
            addr = self.pm.read_longlong(addr + 0x468)
            addr = self.pm.read_longlong(addr + 0x118)
            addr = self.pm.read_longlong(addr + 0x100)
            addr = self.pm.read_longlong(addr + 0x690)
            camera_ptr = self.pm.read_longlong(addr + 0x30)
            if camera_ptr == 0:
                return None
                
            cx = self.pm.read_double(camera_ptr + 0x40)
            cy = self.pm.read_double(camera_ptr + 0x48)
            zx = self.pm.read_double(camera_ptr + 0x20)
            zy = self.pm.read_double(camera_ptr + 0x38)
            return cx, cy, zx, zy
        except:
            return None

    def read_level_id(self, local_ent_ptr=None):
        if local_ent_ptr:
            try:
                addr = self.pm.read_longlong(local_ent_ptr + 0x518)
                level_id = self.pm.read_int(addr + 0x1C4)
                return level_id
            except:
                pass
        # Fallback B
        try:
            addr = self.air_base + 0x120E728
            addr = self.pm.read_longlong(addr)
            addr = self.pm.read_longlong(addr + 0x1C0)
            addr = self.pm.read_longlong(addr + 0x10)
            addr = self.pm.read_longlong(addr + 0x18)
            addr = self.pm.read_longlong(addr + 0xE8)
            return self.pm.read_int(addr + 0x478)
        except:
            pass
        return None

    def update_player_ui(self, phys_ptr, role_lbl, name_lbl, pos_lbl, vel_lbl, speed_lbl, state_lbl, status_lbl, dash_lbl):
        try:
            ent_ptr = self.pm.read_longlong(phys_ptr + 0x0C0)
            x = self.pm.read_double(phys_ptr + 0x140)
            y = self.pm.read_double(phys_ptr + 0x138)
            vx = self.pm.read_double(ent_ptr + 0x218) if ent_ptr > 0x10000 else 0.0
            vy = self.pm.read_double(ent_ptr + 0x1A0) if ent_ptr > 0x10000 else 0.0
            speed = math.sqrt(vx*vx + vy*vy)
            
            legend = self.read_legend(ent_ptr)
            weapon = self.read_weapon(phys_ptr)
            
            is_local_flag = self.pm.read_int(ent_ptr + 0x250)
            dmg = self.pm.read_double(ent_ptr + 0x5D8)
            lives = self.pm.read_int(ent_ptr + 0x2A4)
            facing = self.pm.read_int(ent_ptr + 0x108)
            airborne = self.pm.read_int(ent_ptr + 0x124)
            jumps = self.pm.read_int(ent_ptr + 0x21C)
            is_dashing = self.pm.read_int(ent_ptr + 0x190)
            
            # Identify who is who dynamically
            if is_local_flag in (9, 41):
                role_lbl.config(text="[JOUEUR LOCAL]", fg="#00E5FF")
            else:
                role_lbl.config(text="[ADVERSAIRE / BOT]", fg="#FF1744")
                
            name_lbl.config(text=f"{legend} ({weapon})", fg="#FFFFFF")
            pos_lbl.config(text=f"X: {x:.2f} | Y: {y:.2f}", fg="#AAAAAA")
            
            # Format velocity with signs (+/-)
            vel_lbl.config(text=f"VX: {vx:+.2f} | VY: {vy:+.2f}")
            speed_lbl.config(text=f"Vitesse: {speed:.2f} u/s")
            
            state_lbl.config(text=f"Dégâts: {dmg:.1f}% | Vies: {lives}", fg="#AAAAAA")
            
            facing_str = "Gauche" if facing == 1 else "Droite"
            air_str = "En l'air" if airborne > 0 else "Au sol"
            status_lbl.config(text=f"Sauts: {jumps}/3 | {air_str} | {facing_str}", fg="#AAAAAA")
            
            if is_dashing > 0:
                dash_lbl.config(text=f"Dash CD: {is_dashing}", fg="#FF1744")
            else:
                dash_lbl.config(text="Dash CD: Libre", fg="#00FF00")
                
            return is_local_flag, x, y, vx, vy, is_dashing, facing
        except Exception as e:
            # Clear UI on read failure
            role_lbl.config(text="Attente...", fg="#888888")
            name_lbl.config(text="Non détecté", fg="#888888")
            pos_lbl.config(text="X: 0.00 | Y: 0.00", fg="#888888")
            vel_lbl.config(text="VX: +0.00 | VY: +0.00")
            speed_lbl.config(text="Vitesse: 0.00 u/s")
            state_lbl.config(text="Dégâts: 0.0% | Vies: 0", fg="#888888")
            status_lbl.config(text="Sauts: 0/3 | Sol | Droite", fg="#888888")
            dash_lbl.config(text="Dash CD: Libre", fg="#888888")
            return None

    def update(self):
        if not self.initialized:
            self.root.after(30, self.update)
            return
            
        try:
            current_time = time.time()
            
            # Retrieve latest captured pointer from codecave
            var_addr = self.codecave_addr + 36
            latest_phys = self.pm.read_longlong(var_addr)
            
            if latest_phys != 0:
                ent_ptr = self.pm.read_longlong(latest_phys + 0x0C0)
                if ent_ptr > 0x10000 and ent_ptr < 0x7FFFFFFFFFFF:
                    # Save pointer and timestamp
                    self.captured_entities[latest_phys] = current_time
                    
            # Clear pointers not seen for more than 1.5 seconds
            self.captured_entities = {k: v for k, v in self.captured_entities.items() 
                                      if current_time - v < 1.5}
                                      
            # Explicit slot assignment using local player flags
            p1_phys = None
            p2_phys = None
            
            for phys in self.captured_entities.keys():
                try:
                    ent_ptr = self.pm.read_longlong(phys + 0x0C0)
                    if ent_ptr > 0x10000 and ent_ptr < 0x7FFFFFFFFFFF:
                        is_local_flag = self.pm.read_int(ent_ptr + 0x250)
                        if is_local_flag in (9, 41):
                            p1_phys = phys
                        else:
                            p2_phys = phys
                except:
                    pass
                    
            # Fallback if only one player is found
            if not p1_phys and not p2_phys and len(self.captured_entities) == 1:
                p1_phys = list(self.captured_entities.keys())[0]
            
            local_ent = None
            
            # Update Player 1 HUD
            if p1_phys:
                res1 = self.update_player_ui(p1_phys, self.lbl_p1_role, self.lbl_p1_name, 
                                             self.lbl_p1_pos, self.lbl_p1_vel, self.lbl_p1_speed,
                                             self.lbl_p1_state, self.lbl_p1_status, self.lbl_p1_dash)
                if res1:
                    is_local_flag, x, y, vx, vy, is_dashing, facing = res1
                    if is_local_flag in (9, 41):
                        local_ent = self.pm.read_longlong(p1_phys + 0x0C0)
                        # Dodge detector state machine for local player
                        if self.state == "IDLE":
                            if is_dashing > 0 and self.prev_local_is_dashing == 0:
                                if current_time - self.last_dodge_time > 0.6:
                                    self.state = "ANALYZING"
                                    self.dodge_start_time = current_time
                                    self.start_x = x
                                    self.start_y = y
                                    self.last_dodge_time = current_time
                                    self.lbl_dodge.config(text="Analyse du dash...", fg="#FFA500")
                                    
                        elif self.state == "ANALYZING":
                            elapsed = current_time - self.dodge_start_time
                            dx = x - self.start_x
                            dy = y - self.start_y
                            if elapsed >= 0.07:
                                magnitude = math.sqrt(dx*dx + dy*dy)
                                if magnitude >= 0.025 or elapsed >= 0.12:
                                    self.detected_direction = self.get_direction_8way(dx, dy)
                                    self.state = "DISPLAYING"
                                    
                                    color = "#FF00FF" if "-" in self.detected_direction else "#FF0055"
                                    if self.detected_direction == "Neutre":
                                        color = "#FFFF00"
                                    elif self.detected_direction in ("Gauche", "Droite", "Haut", "Bas"):
                                        color = "#00FF00"
                                        
                                    self.lbl_dodge.config(text=f"⚡ DASH LOCAL: {self.detected_direction}", fg=color)
                                    if "Haut" in self.detected_direction:
                                        self.execute_follow_up(self.detected_direction, facing)
                                        
                        elif self.state == "DISPLAYING":
                            if current_time - self.dodge_start_time >= 0.5:
                                self.state = "IDLE"
                                self.lbl_dodge.config(text="HUD Actif / Prêt", fg="#00E5FF")
                                
                        self.prev_local_is_dashing = is_dashing
            else:
                # Reset Player 1 GUI
                self.lbl_p1_role.config(text="Attente...", fg="#888888")
                self.lbl_p1_name.config(text="Non détecté", fg="#888888")
                self.lbl_p1_pos.config(text="X: 0.00 | Y: 0.00", fg="#888888")
                self.lbl_p1_vel.config(text="VX: +0.00 | VY: +0.00")
                self.lbl_p1_speed.config(text="Vitesse: 0.00 u/s")
                self.lbl_p1_state.config(text="Dégâts: 0.0% | Vies: 0", fg="#888888")
                self.lbl_p1_status.config(text="Sauts: 0/3 | Sol | Droite", fg="#888888")
                self.lbl_p1_dash.config(text="Dash CD: Libre", fg="#888888")

            # Update Player 2 HUD
            if p2_phys:
                res2 = self.update_player_ui(p2_phys, self.lbl_p2_role, self.lbl_p2_name, 
                                             self.lbl_p2_pos, self.lbl_p2_vel, self.lbl_p2_speed,
                                             self.lbl_p2_state, self.lbl_p2_status, self.lbl_p2_dash)
                if res2:
                    is_local_flag, x, y, vx, vy, is_dashing, facing = res2
                    if is_local_flag in (9, 41):
                        local_ent = self.pm.read_longlong(p2_phys + 0x0C0)
                        # State machine fallback if Player 2 is local
                        if self.state == "IDLE":
                            if is_dashing > 0 and self.prev_local_is_dashing == 0:
                                if current_time - self.last_dodge_time > 0.6:
                                    self.state = "ANALYZING"
                                    self.dodge_start_time = current_time
                                    self.start_x = x
                                    self.start_y = y
                                    self.last_dodge_time = current_time
                                    self.lbl_dodge.config(text="Analyse du dash...", fg="#FFA500")
                                    
                        elif self.state == "ANALYZING":
                            elapsed = current_time - self.dodge_start_time
                            dx = x - self.start_x
                            dy = y - self.start_y
                            if elapsed >= 0.07:
                                magnitude = math.sqrt(dx*dx + dy*dy)
                                if magnitude >= 0.025 or elapsed >= 0.12:
                                    self.detected_direction = self.get_direction_8way(dx, dy)
                                    self.state = "DISPLAYING"
                                    self.lbl_dodge.config(text=f"⚡ DASH LOCAL: {self.detected_direction}", fg="#00FF00")
                                    if "Haut" in self.detected_direction:
                                        self.execute_follow_up(self.detected_direction, facing)
                                        
                        elif self.state == "DISPLAYING":
                            if current_time - self.dodge_start_time >= 0.5:
                                self.state = "IDLE"
                                self.lbl_dodge.config(text="HUD Actif / Prêt", fg="#00E5FF")
                        self.prev_local_is_dashing = is_dashing
            else:
                # Reset Player 2 GUI
                self.lbl_p2_role.config(text="Attente...", fg="#888888")
                self.lbl_p2_name.config(text="Non détecté", fg="#888888")
                self.lbl_p2_pos.config(text="X: 0.00 | Y: 0.00", fg="#888888")
                self.lbl_p2_vel.config(text="VX: +0.00 | VY: +0.00")
                self.lbl_p2_speed.config(text="Vitesse: 0.00 u/s")
                self.lbl_p2_state.config(text="Dégâts: 0.0% | Vies: 0", fg="#888888")
                self.lbl_p2_status.config(text="Sauts: 0/3 | Sol | Droite", fg="#888888")
                self.lbl_p2_dash.config(text="Dash CD: Libre", fg="#888888")

            # Camera and Map HUD
            cam = self.read_camera()
            if cam:
                cx, cy, zx, zy = cam
                self.lbl_camera.config(text=f"Camera: X={cx:.1f} Y={cy:.1f} | Echelle X={zx:.3f} Y={zy:.3f}", fg="#888888")
            else:
                self.lbl_camera.config(text="Camera: Non disponible", fg="#555555")
                
            level_id = self.read_level_id(local_ent)
            if level_id is not None:
                level_name = LEVELS.get(level_id, f"ID de Map {level_id}")
                self.lbl_level.config(text=f"Terrain: {level_name}", fg="#888888")
            else:
                self.lbl_level.config(text="Terrain: En attente...", fg="#555555")

        except Exception as e:
            self.initialized = False
            self.lbl_status.config(text=f"Erreur update / Reconnexion... ({e})", fg="#FF1744")
            
        self.root.after(30, self.update)

    def root_close(self):
        if self.initialized:
            self.cleanup()
        self.root.destroy()

    def cleanup(self):
        if self.target_addr and self.pm:
            try:
                # Restore original JIT bytes
                orig = b"\xF2\x0F\x11\x80\x40\x01\x00\x00\x48\x8B\x88\xC0\x00\x00\x00"
                old_protect = ctypes.c_ulong()
                ctypes.windll.kernel32.VirtualProtectEx(
                    self.pm.process_handle,
                    ctypes.c_void_p(self.target_addr),
                    ctypes.c_size_t(15),
                    PAGE_EXECUTE_READWRITE,
                    ctypes.byref(old_protect)
                )
                self.pm.write_bytes(self.target_addr, orig, 15)
                ctypes.windll.kernel32.VirtualProtectEx(
                    self.pm.process_handle,
                    ctypes.c_void_p(self.target_addr),
                    ctypes.c_size_t(15),
                    old_protect,
                    ctypes.byref(old_protect)
                )
                print("[+] Original bytes restored successfully.")
            except Exception as e:
                print(f"[-] Cleanup error: {e}")

if __name__ == "__main__":
    overlay = BrawlhallaOverlayV2()
