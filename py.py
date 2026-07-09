import pymem
import pymem.process
import time

pm = pymem.Pymem("Brawlhalla.exe")
air = pymem.process.module_from_name(pm.process_handle, "Adobe AIR.dll")
air_base = air.lpBaseOfDll

STATIC_X = 0x12159A8
OFF_X_ADDR = 0x69C

FACING_BASE = 0x1218FE0

# Le VRAI chemin (avec 0x0 au début!)
FACING_PATH = [0x0, 0x830, 0x4E0, 0x10, 0x958]

def safe_read_ptr(pm, addr):
    try:
        val = pm.read_longlong(addr)
        if val < 0x10000 or val > 0x7FFFFFFFFFFF:
            return None
        return val
    except:
        return None

def resolve_facing_path(pm, base, offsets):
    """Résout la chaîne complète"""
    addr = base
    for i, off in enumerate(offsets[:-1]):
        addr = safe_read_ptr(pm, addr + off)
        if addr is None:
            return None
    # Dernier offset = position de la valeur
    return addr + offsets[-1]

def read_x_addr():
    ptr = pm.read_longlong(air_base + STATIC_X)
    return ptr + OFF_X_ADDR

# Résolution du chemin facing
base_addr = air_base + FACING_BASE
facing_addr = resolve_facing_path(pm, base_addr, FACING_PATH)

if facing_addr is None:
    print("[-] Impossible de résoudre le chemin facing")
    exit(1)

print(f"[+] Chemin résolu!")
print(f"    Adresse finale facing: {hex(facing_addr)}")

# Test lecture
try:
    test_val = pm.read_uchar(facing_addr)
    print(f"    Valeur actuelle: {test_val}")
except Exception as e:
    print(f"    Erreur lecture: {e}")
    exit(1)

print(f"\n[*] Lecture en temps réel (Ctrl+C pour arrêter)")
print("[*] Bouge GAUCHE/DROITE dans le jeu!\n")

while True:
    try:
        # X/Y
        x_addr = read_x_addr()
        x = pm.read_float(x_addr)
        y = pm.read_float(x_addr + 8)
        
        # Facing (uint8)
        facing = pm.read_uchar(facing_addr)
        
        if facing == 0:
            dir_str = "Droite -->"
        elif facing == 1:
            dir_str = "<-- Gauche"
        else:
            dir_str = f"? ({facing})"
            
        print(f"X={x:8.2f} Y={y:8.2f} | {dir_str}    ", end='\r')
        
    except KeyboardInterrupt:
        break
    except Exception as e:
        print(f"\n[!] Erreur: {e}")
        # Retente résolution
        facing_addr = resolve_facing_path(pm, base_addr, FACING_PATH)
        
    time.sleep(0.05)

print("\n\nTerminé.")