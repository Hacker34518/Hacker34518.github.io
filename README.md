# DualSense & DualShock 4 Windows Audio & Mic Mute Sync (v36)

Herramienta ligera e independiente para Windows que gestiona el audio nativo, el botón físico de silencio y los indicadores LED de los mandos **PlayStation 5 DualSense** y **PlayStation 4 DualShock 4**, conectados tanto por **cable USB** como por **Bluetooth**.

![Plataforma](https://img.shields.io/badge/Plataforma-Windows_10%2F11-blue)
![Python](https://img.shields.io/badge/Python-3.8%2B-green)
![Mandos](https://img.shields.io/badge/Mandos-PS5_DualSense_%7C_PS4_DualShock_4-blueviolet)
![Conexión](https://img.shields.io/badge/Conexi%C3%B3n-USB_%7C_Bluetooth-informational)

---

## Características Principales

* **Soporte Dual (PS5 y PS4) por USB y Bluetooth**: Compatible con **DualSense (PS5)** (reportes `0x02` USB / `0x31` Bluetooth) y **DualShock 4 v1/v2 (PS4)** (reportes `0x05` USB / `0x11` Bluetooth con validación CRC-32).
* **Compatibilidad Total con Juegos (Vibración, Háptica HD y Gatillos Libres)**: Los paquetes HID de salida restringen sus banderas exclusivamente a los canales de audio (`valid_flag0 = 0xF0`) y al LED de silencio (`valid_flag1 = 0x81`). De este modo, **los motores de vibración, la háptica HD, los gatillos adaptativos y la barra de luz** quedan 100% libres bajo el control exclusivo de los juegos.
* **Sincronización de LED Naranja / Barra RGB**: Al presionar el botón físico de silencio bajo el logo de PS en el DualSense (o alternar desde la interfaz), se enciende/apaga al instante el LED naranja en PS5 o cambia el color de la barra LED en PS4.
* **Muteo de Triple Capa (Ganancia Cero)**:
  * Silencio por hardware en el chip DAC del DualSense (`Byte 7 / 8 = 0x00`).
  * Muteo a nivel de sistema operativo mediante la API nativa de Windows `IMMDeviceEnumerator`.
  * Reducción forzada de ganancia al **0%** (`Scalar 0.0`) en todos los micrófonos activos para evitar filtraciones de audio en **WhatsApp, Discord y navegadores web**.
* **Detector de Steam y Multi-idioma**: Detecta automáticamente si `steam.exe` está en segundo plano interfiriendo con el LED naranja e incluye interfaz en **Español e Inglés** con guardado persistente (`config.json`).
* **Auto-Arranque Silencioso**: Incluye scripts para iniciar automáticamente en segundo plano junto con Windows sin mostrar consola.

---

## Notas de Conexión (USB y Bluetooth)

> **Compatible con Cable USB y Bluetooth en Windows 10/11.**
> * **Por Cable USB:** Permite el control completo del altavoz integrado, salida de auriculares 3.5 mm, micrófono, botón físico de silencio y LED naranja/RGB.
> * **Por Bluetooth:** Soporta control del botón físico de silencio, LED naranja (PS5) / barra RGB (PS4) y sincronización con el micrófono de Windows mediante reportes extendidos con firma CRC-32 *(nota: el audio por altavoz integrado del mando depende de las limitaciones del perfil Bluetooth de Sony en Windows)*.

---

## Cómo Usar / Compilar

### Opción 1: Ejecutar con Python
1. Instala las dependencias necesarias abriendo una terminal en la carpeta del proyecto:
   ```bash
   pip install hidapi pycaw comtypes pyinstaller
   ```
2. Inicia la aplicación ejecutando el script de la interfaz gráfica:
   ```bash
   python DualSense_Volume_Control_GUI.py
   ```

### Opción 2: Compilar a un archivo Ejecutable (.exe)
Si no quieres abrir la terminal cada vez, puedes empaquetar la aplicación:
1. Haz doble clic sobre el archivo **`Compilar_A_EXE.bat`** incluido en la carpeta.
2. El script automatizado utilizará `pyinstaller` para generar un ejecutable independiente sin consola.
3. Encontrarás tu archivo **`DualSense_Volume_Control.exe`** final listo para usar dentro de la nueva carpeta llamada `dist/`.

---

## Configuración de Auto-Arranque

Para lograr que el programa se abra de forma invisible y automática cada vez que inicies sesión en Windows *(requiere haber compilado primero el `.exe` con `Compilar_A_EXE.bat`)*:

* **Para Activar**: Haz doble clic sobre el archivo **`Instalar_AutoArranque_Sin_UAC.bat`** y acepta el permiso de administrador una única vez para registrar la tarea programada.
* **Para Desactivar**: Si en algún momento deseas quitarlo o cerrar la herramienta por completo, ejecuta **`Desinstalar_AutoArranque_Y_Cerrar_Proceso.bat`**.

---

## Estructura del Proyecto

* **`DualSense_Volume_Control_GUI.py`**: Código principal con la lógica HID (USB/Bluetooth), control de audio de Windows e interfaz gráfica bilingüe.
* **`Compilar_A_EXE.bat`**: Script para compilar el código a binario ejecutable de Windows de forma automática.
* **`Instalar_AutoArranque_Sin_UAC.bat`**: Registra la aplicación en el Programador de Tareas de Windows.
* **`Desinstalar_AutoArranque_Y_Cerrar_Proceso.bat`**: Limpia el inicio del sistema y detiene el proceso en segundo plano.
* **`LEEME.txt`**: Documentación rápida de usuario en texto plano.
