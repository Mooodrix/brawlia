import pymem
import pymem.process
import time
import math
import tkinter as tk
from tkinter import font as tkfont
import threading
import ctypes
from ctypes import wintypes

# SendInput Windows API pour vitesse maximale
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
        ("dwExtraInfo", ctypes.c_ulonglong)  # Fix ici
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("ki", KEYBDINPUT)
    ]

def send_key_fast(vk_code, press=True):
    """Envoi direct via Windows API - beaucoup plus rapide que pydirectinput"""
    flags = 0 if press else KEYEVENTF_KEYUP
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.ki = KEYBDINPUT(wVk=vk_code, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

# Codes touches (à adapter selon ta config)
VK_SPACE = 0x20
VK_A = 0x41  # Gauche
VK_D = 0x44  # Droite
VK_C = 0x43  # Attaque rapide

class DodgeOverlay:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Brawlhalla Dodge Detector")
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.attributes('-alpha', 0.85)
        self.root.configure(bg="#000000")
        self.root.geometry("+10+10")
        
        font_title = tkfont.Font(family="Consolas", size=12, weight="bold")
        font_main = tkfont.Font(family="Consolas", size=14, weight="bold")
        font_small = tkfont.Font(family="Consolas", size=11)
        
        frame = tk.Frame(self.root, bg="#000000", padx=15, pady=10)
        frame.pack()
        
        tk.Label(frame, text="BRAWLHALLA DODGE", font=font_title, 
                fg="#FFFFFF", bg="#000000").pack(anchor="w")
        tk.Label(frame, text="─" * 25, fg="#333333", bg="#000000").pack(anchor="w")
        
        self.lbl_pos = tk.Label(frame, text="POS: X=0.00 Y=0.00 | Facing: -\nVel Raw: -",
                               font=font_small, fg="#AAAAAA", bg="#000000", justify="left")
        self.lbl_pos.pack(anchor="w", pady=(5,0))
        
        self.lbl_dodge = tk.Label(frame, text="Libre", font=font_main,
                                 fg="#00FFFF", bg="#000000")
        self.lbl_dodge.pack(anchor="w", pady=(10,0))
        
        self.lbl_status = tk.Label(frame, text="Auto: OFF", font=font_small,
                                  fg="#666666", bg="#000000")
        self.lbl_status.pack(anchor="w")
        
        tk.Label(frame, text="[F10] Fermer | [F9] Toggle Auto", 
                font=tkfont.Font(family="Consolas", size=9),
                fg="#666666", bg="#000000").pack(anchor="w", pady=(10,0))
        
        self.root.bind("<F10>", lambda e: self.root.destroy())
        self.root.bind("<F9>", lambda e: self.toggle_auto())
        
        # State
        self.state = "IDLE"
        self.dodge_start_time = 0
        self.start_x = self.start_y = 0
        self.detected_direction = "Libre"
        self.last_dodge_time = 0
        self.auto_enabled = False
        
        self.init_pymem()
        self.update()
        self.root.mainloop()
    
    def toggle_auto(self):
        self.auto_enabled = not self.auto_enabled
        status = "ON" if self.auto_enabled else "OFF"
        color = "#00FF00" if self.auto_enabled else "#666666"
        self.lbl_status.config(text=f"Auto: {status}", fg=color)
        print(f"Auto-follow: {status}")
    
    def init_pymem(self):
        try:
            self.pm = pymem.Pymem("Brawlhalla.exe")
            self.air = pymem.process.module_from_name(self.pm.process_handle, "Adobe AIR.dll")
            self.air_base = self.air.lpBaseOfDll
            
            self.STATIC_X = 0x12159A8
            self.OFF_X_ADDR = 0x69C
            self.FACING_STATIC = 0x1218FE0
            self.FACING_OFFSETS = [0x830, 0x4E0, 0x10, 0x958]
            self.DODGE_UNIV_STATIC = 0x1218FE0
            self.DODGE_UNIV_OFFSETS = [0x830, 0x4E0, 0x10, 0x8AC]
            self.DELTA_THRESHOLD = 1000000
            
            self.prev_dodge_univ = None
            while self.prev_dodge_univ is None:
                try:
                    self.prev_dodge_univ = self.read_dodge_univ()
                except:
                    time.sleep(0.1)
            self.initialized = True
        except Exception as e:
            self.lbl_dodge.config(text=f"Erreur: {e}", fg="#FF0000")
            self.initialized = False
    
    def read_x_addr(self):
        ptr = self.pm.read_longlong(self.air_base + self.STATIC_X)
        return ptr + self.OFF_X_ADDR
    
    def read_facing(self):
        addr = self.air_base + self.FACING_STATIC
        addr = self.pm.read_longlong(addr)
        addr = self.pm.read_longlong(addr + self.FACING_OFFSETS[0])
        addr = self.pm.read_longlong(addr + self.FACING_OFFSETS[1])
        addr = self.pm.read_longlong(addr + self.FACING_OFFSETS[2])
        return self.pm.read_int(addr + self.FACING_OFFSETS[3])
    
    def read_dodge_univ(self):
        addr = self.air_base + self.DODGE_UNIV_STATIC
        addr = self.pm.read_longlong(addr)
        addr = self.pm.read_longlong(addr + self.DODGE_UNIV_OFFSETS[0])
        addr = self.pm.read_longlong(addr + self.DODGE_UNIV_OFFSETS[1])
        addr = self.pm.read_longlong(addr + self.DODGE_UNIV_OFFSETS[2])
        return self.pm.read_int(addr + self.DODGE_UNIV_OFFSETS[3])
    
    def read_velocity(self):
        try:
            addr = self.air_base + 0x120EB58
            addr = self.pm.read_longlong(addr)
            addr = self.pm.read_longlong(addr + 0xD78)
            addr = self.pm.read_longlong(addr + 0x330)
            addr = self.pm.read_longlong(addr + 0xAF0)
            return self.pm.read_int(addr + 0x2E8)
        except:
            return None
    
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
        
        # Délais critiques pour Brawlhalla (en secondes)
        DELAY_BETWEEN_KEYS = 0.02
        DELAY_DOUBLE_JUMP = 0.08
        DELAY_JUMP_TO_DODGE = 0.05
        
        def send(vk, up=False):
            inp = INPUT()
            inp.type = INPUT_KEYBOARD
            inp.ki = KEYBDINPUT(wVk=vk, wScan=0, 
                               dwFlags=KEYEVENTF_KEYUP if up else 0, time=0, dwExtraInfo=0)
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        
        VK_SPACE = 0x20
        VK_D = 0x44
        VK_C = 0x43
        
        try:  # ← try commence ici, pas avant les def/constants
            # Séquence avec timings réalistes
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
            
        except Exception as e:  # ← 8 espaces (aligné avec try)
            print(f"ERREUR: {e}")
    
    def update(self):
        if not self.initialized:
            self.root.after(30, self.update)
            return
        
        try:
            x_addr = self.read_x_addr()
            x = self.pm.read_float(x_addr)
            y = self.pm.read_float(x_addr + 8)
            facing = self.read_facing()
            dodge_univ = self.read_dodge_univ()
            
            current_time = time.time()
            facing_str = "Droite" if facing == 0 else "Gauche"
            vel = self.read_velocity()
            vel_str = f"{vel}" if vel is not None else "N/A"
            
            self.lbl_pos.config(text=f"POS: X={x:.2f} Y={y:.2f} | Facing: {facing_str}\nVel Raw: {vel_str}")
            
            if self.state == "IDLE":
                if abs(dodge_univ - self.prev_dodge_univ) > self.DELTA_THRESHOLD:
                    if current_time - self.last_dodge_time > 0.6:
                        self.state = "ANALYZING"
                        self.dodge_start_time = current_time
                        self.start_x = x
                        self.start_y = y
                        self.last_dodge_time = current_time
                        self.lbl_dodge.config(text="Analyse...", fg="#FFA500")
                    
                    self.prev_dodge_univ = dodge_univ
            
            elif self.state == "ANALYZING":
                elapsed = current_time - self.dodge_start_time
                dx = x - self.start_x
                dy = y - self.start_y
                
                if elapsed >= 0.07:
                    magnitude = math.sqrt(dx*dx + dy*dy)
                    
                    if magnitude >= 0.025 or elapsed >= 0.12:
                        self.detected_direction = self.get_direction_8way(dx, dy)
                        self.state = "DISPLAYING"
                        
                        if self.detected_direction == "Neutre":
                            color = "#FFFF00"
                        elif "-" in self.detected_direction:
                            color = "#FF00FF"
                        else:
                            color = "#FF0055"
                        
                        self.lbl_dodge.config(text=f"⚡ {self.detected_direction}", fg=color)
                        
                        if "Haut" in self.detected_direction:
                            self.execute_follow_up(self.detected_direction, facing)
            
            elif self.state == "DISPLAYING":
                if current_time - self.dodge_start_time >= 0.4:
                    self.state = "IDLE"
                    self.lbl_dodge.config(text="Libre", fg="#00FFFF")
            
        except Exception as e:
            pass
        
        self.root.after(30, self.update)

if __name__ == "__main__":
    print("⚠️  ATTENTION: L'auto-input peut causer un ban!")
    print("Appuyez sur F9 pour activer/désactiver le suivi auto")
    print("Appuyez sur F10 pour fermer")
    overlay = DodgeOverlay()