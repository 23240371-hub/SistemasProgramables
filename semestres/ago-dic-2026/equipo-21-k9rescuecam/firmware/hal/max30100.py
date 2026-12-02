import network

import socket
import time

import dht

from machine import Pin, PWM, I2C, UART

from max30100 import MAX30100



# ==========================================

# 1. RED WI-FI

# ==========================================

SSID = "MSI123"

PASSWORD = "polloymole"



wlan = network.WLAN(network.STA_IF)

wlan.active(False)

time.sleep(0.5)

wlan.active(True)



def conectar_wifi(timeout_s=20):

wlan.connect(SSID, PASSWORD)

print("Conectando ESP32 Principal a Wi-Fi...")

inicio = time.time()

while not wlan.isconnected():

if time.time() - inicio > timeout_s:

print("Reintentando conexion Wi-Fi...")

wlan.disconnect()

time.sleep(0.5)

wlan.connect(SSID, PASSWORD)

inicio = time.time()

time.sleep(0.5)



conectar_wifi()

ip_esp = wlan.ifconfig()[0]

print("\n====================================")

print("¡ESP32 Principal Lista!")

print(f"IP Asignada: http://{ip_esp}")

print("====================================\n")



# ==========================================

# 2. HARDWARE: SENSORES Y ACTUADORES

# ==========================================

# Servomotor SG90 en GPIO 4 con apagado PWM para evitar tirones

servo = PWM(Pin(4), freq=50)



# Posición inicial/cerrada en ~90° y apertura hacia 0°

ANGULO_CERRADO = 90

ANGULO_ABIERTO = 0

TIEMPO_APERTURA_S = 0.5 # Ajusta este tiempo (ej. 0.3 a 0.7 s) según qué tanto caiga



def set_angulo(ang):

ang = max(0, min(180, ang))

duty = int(26 + (ang / 180.0) * 97)

servo.duty(duty)

time.sleep(0.35)

servo.duty(0)



# Inicia en la posición cerrada (90°) y vuelve ahí al terminar cada ciclo

set_angulo(ANGULO_CERRADO)



# Buzzer en GPIO 0 y Motor Vibrador (usa un pin libre si ya moviste el del GPIO 16)

buzzer = PWM(Pin(25), freq=2000, duty=0)

motor_vibe = Pin(16, Pin.OUT)

motor_vibe.value(0)

estado_buzzer = False



def encender_alerta():

global estado_buzzer

estado_buzzer = True

buzzer.duty(512)

motor_vibe.value(1)



def apagar_alerta():

global estado_buzzer

estado_buzzer = False

buzzer.duty(0)

motor_vibe.value(0)



def vibrar_pulso(duracion_ms=800):

motor_vibe.value(1)

time.sleep_ms(duracion_ms)

motor_vibe.value(0)



# Sensor DHT11 en GPIO 2

sensor_dht = dht.DHT11(Pin(2))



def leer_dht():

try:

sensor_dht.measure()

return sensor_dht.temperature(), sensor_dht.humidity()

except Exception:

return 0, 0



# Acelerometro MPU-6050 (SDA: GPIO 14, SCL: GPIO 15)

i2c_mpu = I2C(0, scl=Pin(15), sda=Pin(14), freq=400000)

MPU_ADDR = 0x68



def init_mpu():

try:

i2c_mpu.writeto_mem(MPU_ADDR, 0x6B, bytes([0]))

except Exception:

pass



def leer_mpu():

try:

data = i2c_mpu.readfrom_mem(MPU_ADDR, 0x3B, 6)

def to_int(msb, lsb):

val = (msb << 8) | lsb

return val - 65536 if val > 32767 else val

ax = round(to_int(data[0], data[1]) / 16384.0, 2)

ay = round(to_int(data[2], data[3]) / 16384.0, 2)

az = round(to_int(data[4], data[5]) / 16384.0, 2)

return ax, ay, az

except Exception as e:

print("Error MPU:", e)

return 0.0, 0.0, 0.0



init_mpu()



# Sensor MAX30100 (SDA: GPIO 21, SCL: GPIO 22 en Bus I2C(1) a 100kHz)

try:

i2c_max = I2C(1, scl=Pin(22), sda=Pin(21), freq=100000)

sensor_max = MAX30100(i2c_max)

except Exception as e:

print("Error init MAX30100:", e)

sensor_max = None



def leer_max30100():

if sensor_max is None:

return 0, 0

try:

return sensor_max.read_fifo()

except Exception:

return 0, 0



# ==========================================

# GPS NEO-6M (UART 2 -> TX: 17, RX: 16)

# ==========================================

gps_uart = UART(2, baudrate=9600, tx=17, rx=16)



lat_val = 0.0

lon_val = 0.0

sats_val = 0



def leer_gps():

global lat_val, lon_val, sats_val

try:

while gps_uart.any():

line = gps_uart.readline()

if not line:

break

try:

line_str = line.decode('utf-8').strip()

except Exception:

continue



if line_str.startswith('$GPGGA'):

parts = line_str.split(',')

if len(parts) > 7 and parts[2] and parts[4]:

lat_raw = float(parts[2])

lat_deg = int(lat_raw / 100)

lat_min = lat_raw % 100

lat_temp = lat_deg + (lat_min / 60.0)

if parts[3] == 'S':

lat_temp = -lat_temp

lat_val = lat_temp



lon_raw = float(parts[4])

lon_deg = int(lon_raw / 100)

lon_min = lon_raw % 100

lon_temp = lon_deg + (lon_min / 60.0)

if parts[5] == 'W':

lon_temp = -lon_temp

lon_val = lon_temp



if len(parts) > 7 and parts[7]:

sats_val = int(parts[7])

except Exception:

pass



# ==========================================

# 3. SERVIDOR HTTP NO BLOQUEANTE

# ==========================================

server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

server.bind(('', 80))

server.listen(5)

server.settimeout(0.5)



print("Servidor HTTP listo para recibir peticiones...")



while True:

try:

if not wlan.isconnected():

conectar_wifi(timeout_s=10)



leer_gps()

conn, addr = server.accept()

conn.settimeout(1.0)

req = conn.recv(1024).decode('utf-8')



if '/soltar_premio' in req:

print(">>> Abriendo compuerta del premio...")

set_angulo(ANGULO_ABIERTO)

time.sleep(TIEMPO_APERTURA_S)

set_angulo(ANGULO_CERRADO)

conn.send(b'HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n\r\nOK')



elif '/buzzer_on' in req:

encender_alerta()

conn.send(b'HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n\r\nOK')



elif '/buzzer_off' in req:

apagar_alerta()

conn.send(b'HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n\r\nOK')



elif '/vibrar_pulso' in req:

vibrar_pulso(1000)

conn.send(b'HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n\r\nOK')



elif '/data' in req:

leer_gps()

t, h = leer_dht()

ax, ay, az = leer_mpu()

ir, red = leer_max30100()

json_data = (

f'{{"temp":{t},"hum":{h},"ax":{ax},"ay":{ay},"az":{az},'

f'"ir":{ir},"red":{red},"buzzer":{1 if estado_buzzer else 0},'

f'"lat":{lat_val},"lon":{lon_val},"satellites":{sats_val}}}'

)

conn.send(

b'HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\n'

b'Content-Type: application/json\r\n\r\n' + json_data.encode()

)



else:

conn.send(b'HTTP/1.1 404 Not Found\r\n\r\n')



conn.close()

except OSError:

pass

except Exception:

try:

conn.close()

except Exception:

pass