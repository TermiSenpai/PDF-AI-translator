# 📘 PDF AI Translator (JA/EN/ES)

Aplicación en **Python** para traducir documentos **PDF y EPUB** entre **japonés ⇄ inglés ⇄ español**.  
El traductor **preserva títulos, párrafos e imágenes** y permite exportar la traducción a un nuevo PDF.  

---

## 🚀 Requisitos

- [Python 3.10+](https://www.python.org/downloads/)  
- GPU NVIDIA (opcional, recomendado para acelerar la traducción con PyTorch)  
- Windows, Linux o macOS  

---

## 🔧 Instalación

### 1️⃣ Clonar o descargar el proyecto
```powershell
git clone https://github.com/tuusuario/pdf-ai-translator.git
cd pdf-ai-translator
```

### 2️⃣ Crear el entorno virtual
En **Windows (PowerShell)**:
```powershell
python -m venv .venv
.venv\Scripts\Activate
```

En **Linux/Mac**:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3️⃣ Instalar dependencias

> ⚠️ Es **necesario tener el entorno `.venv` activado** antes de instalar.  
> Si no tienes, créalo con los pasos anteriores.

#### ✅ Opción A – CPU (más simple, pero más lento)
```powershell
pip install -r requirements.txt
```

#### 🚀 Opción B – GPU (recomendado si tienes NVIDIA con CUDA 12.4)
```powershell
pip install -r requirements-gpu.txt
```

Esto instalará PyTorch con soporte CUDA para aprovechar la aceleración por GPU.

---

## ▶️ Uso

Ejecuta la aplicación con:

```powershell
python translator_gui.py
```

Pasos básicos:
1. Selecciona un archivo **PDF** o **EPUB**.  
2. Elige idioma de **entrada** y **salida**.  
3. El programa traduce por párrafos, preservando títulos.  
4. Exporta el resultado a un **nuevo PDF traducido**.  

---

## 📂 Archivos importantes

- `translator_gui.py` → Interfaz gráfica principal.  
- `requirements.txt` → Dependencias estándar (CPU).  
- `requirements-gpu.txt` → Dependencias con soporte CUDA (GPU NVIDIA).  
- `sample_text_image.pdf` → PDF de ejemplo para pruebas.  
- `LICENSE.md` → Licencia MIT.  

---

## 💡 Notas útiles

- Siempre activa el entorno virtual antes de instalar dependencias:
  ```powershell
  .venv\Scripts\Activate
  ```
- Si cambias de PC o borras el entorno, basta con recrearlo y ejecutar:
  ```powershell
  pip install -r requirements.txt
  ```
- Para un rendimiento óptimo usa la versión **GPU**.  

---

## 🤝 Contribuir

1. Haz un **fork** del proyecto  
2. Crea una rama (`git checkout -b feature-nueva`)  
3. Realiza tus cambios y haz commit (`git commit -m "añadida nueva función"`)  
4. Sube la rama (`git push origin feature-nueva`)  
5. Abre un **Pull Request**  

---

## 📜 Licencia

Este proyecto está bajo la licencia **MIT**.  
Puedes usarlo, modificarlo y distribuirlo libremente.
