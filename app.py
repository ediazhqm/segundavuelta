import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import time
import re
import os
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# --- 1. CONFIGURACIÓN INICIAL DE STREAMLIT ---
st.set_page_config(page_title="Monitor ONPE - Tiempo Real", page_icon="🇵🇪", layout="wide")

URL = "https://resultadosegundavuelta.onpe.gob.pe/main/resumen"

if 'votos_k_ant' not in st.session_state:
    st.session_state['votos_k_ant'] = None
if 'votos_s_ant' not in st.session_state:
    st.session_state['votos_s_ant'] = None
if 'ultima_actualizacion' not in st.session_state:
    st.session_state['ultima_actualizacion'] = "Esperando primera lectura..."

# --- 2. FUNCIONES DE EXTRACCIÓN Y LIMPIEZA ---
def configurar_navegador():
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu") # Necesario para servidores Linux
    chrome_options.add_argument("--window-size=1920x1080")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    return driver

def extraer_datos():
    driver = configurar_navegador()
    try:
        driver.get(URL)
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.XPATH, "//*[contains(text(), 'KEIKO SOFIA')]"))
        )
        time.sleep(2) 
        
        texto_pagina = driver.find_element(By.TAG_NAME, "body").text
        
        match_actas = re.search(r'Actas contabilizadas\s+([\d\.]+)\s*%', texto_pagina, re.IGNORECASE)
        match_total = re.search(r'Total de actas:\s*([\d,]+)', texto_pagina, re.IGNORECASE)
        match_keiko = re.search(r'FUERZA POPULAR\s+([\d\',]+)\s*votos', texto_pagina, re.IGNORECASE)
        match_sanchez = re.search(r'JUNTOS POR EL PER[UÚ]\s+([\d\',]+)\s*votos', texto_pagina, re.IGNORECASE)
        
        datos = {
            "Fecha_Consulta": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Actas_Contabilizadas_%": match_actas.group(1) + " %" if match_actas else "Error",
            "Total_Actas": match_total.group(1) if match_total else "Error",
            "Votos_Keiko": match_keiko.group(1) + " votos" if match_keiko else "Error Keiko",
            "Votos_Sanchez": match_sanchez.group(1) + " votos" if match_sanchez else "Error Sánchez"
        }
        return datos
    except Exception as e:
        return None
    finally:
        driver.quit()

def limpiar_votos(votos_str):
    try:
        solo_numeros = re.sub(r'[^\d]', '', str(votos_str))
        return int(solo_numeros)
    except:
        return None

def guardar_en_csv(nuevo_registro):
    archivo_csv = "historico_onpe.csv"
    df_nuevo = pd.DataFrame([nuevo_registro])
    try:
        df_nuevo.to_csv(archivo_csv, mode='a', header=not os.path.exists(archivo_csv), index=False, encoding='utf-8')
    except:
        pass

# --- 3. ALERTA SONORA PARA EL NAVEGADOR ---
def emitir_alerta_web():
    beep_html = """
    <script>
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    function playBeep() {
        const oscillator = audioCtx.createOscillator();
        const gainNode = audioCtx.createGain();
        oscillator.connect(gainNode);
        gainNode.connect(audioCtx.destination);
        oscillator.type = 'sine';
        oscillator.frequency.setValueAtTime(1000, audioCtx.currentTime);
        gainNode.gain.setValueAtTime(1, audioCtx.currentTime);
        oscillator.start();
        setTimeout(function() { oscillator.stop(); }, 500);
    }
    playBeep();
    setTimeout(playBeep, 600);
    </script>
    """
    st.components.v1.html(beep_html, height=0)

# --- 4. FUNCIÓN DEL GRÁFICO ---
def generar_grafico():
    archivo_csv = "historico_onpe.csv"
    if not os.path.exists(archivo_csv):
        return None, None

    data = []
    with open(archivo_csv, "r", encoding="utf-8") as f:
        lines = f.readlines()

    for line in lines[1:]: 
        line = line.strip()
        if not line: continue
        partes = line.split("votos")
        if len(partes) >= 3:
            fecha_str = line.split(',')[0]
            
            def extract_number(text):
                t = text.replace('"', '').replace("'", "")
                parts_comma = t.split(',')
                p_last = parts_comma[-1].strip()
                p_prev = parts_comma[-2].strip() if len(parts_comma) > 1 else ""
                if p_prev.isdigit() and p_last.isdigit():
                    return int(p_prev + p_last)
                elif p_last.isdigit():
                    return int(p_last)
                return None

            k = extract_number(partes[0])
            s = extract_number(partes[1])
            if k is not None and s is not None:
                 data.append({'Fecha': fecha_str, 'Votos_Keiko': k, 'Votos_Sanchez': s})

    if not data:
        return None, None

    df = pd.DataFrame(data).drop_duplicates()
    df['Fecha'] = pd.to_datetime(df['Fecha'], format='mixed')
    df = df.sort_values('Fecha')
    df['Total'] = df['Votos_Keiko'] + df['Votos_Sanchez']
    df['% Keiko'] = (df['Votos_Keiko'] / df['Total']) * 100
    df['% Sanchez'] = (df['Votos_Sanchez'] / df['Total']) * 100

    ultima_fecha = df['Fecha'].iloc[-1].strftime('%d-%b %H:%M:%S')
    ultimo_k = df['% Keiko'].iloc[-1]
    ultimo_s = df['% Sanchez'].iloc[-1]

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(df['Fecha'], df['% Keiko'], label='Keiko', color='orange', linewidth=2)
    ax.plot(df['Fecha'], df['% Sanchez'], label='Sánchez', color='red', linewidth=2)
    
    ax.scatter(df['Fecha'].iloc[-1], ultimo_k, color='orange', s=100, zorder=5, edgecolor='black')
    ax.scatter(df['Fecha'].iloc[-1], ultimo_s, color='red', s=100, zorder=5, edgecolor='black')

    ax.set_xlabel('Fecha y Hora')
    ax.set_ylabel('Porcentaje de Votos (%)')
    ax.legend(loc='lower left')
    ax.grid(True, linestyle='--', alpha=0.7)
    plt.xticks(rotation=45)
    plt.tight_layout()
    
    return fig, df

# --- 5. INTERFAZ DE USUARIO (UI) ---
st.title("🇵🇪 Monitor de Resultados ONPE en Tiempo Real")

with st.sidebar:
    st.header("⚙️ Configuración")
    intervalo = st.number_input("Minutos entre actualizaciones:", min_value=1, value=1, step=1)
    st.info(f"El sistema extraerá nuevos datos automáticamente cada {intervalo} minuto(s).")
    if st.button("Forzar Actualización Ahora"):
        st.rerun()

panel_metricas = st.container()
panel_alertas = st.empty()
panel_grafico = st.container()

with st.spinner("Conectando a la ONPE y obteniendo datos..."):
    registro = extraer_datos()

if registro:
    guardar_en_csv(registro)
    st.session_state['ultima_actualizacion'] = registro['Fecha_Consulta']
    
    votos_actuales_k = limpiar_votos(registro["Votos_Keiko"])
    votos_actuales_s = limpiar_votos(registro["Votos_Sanchez"])
    
    if votos_actuales_k and votos_actuales_s:
        votos_k_ant = st.session_state['votos_k_ant']
        votos_s_ant = st.session_state['votos_s_ant']
        
        if votos_k_ant is not None and votos_s_ant is not None:
            if votos_actuales_k != votos_k_ant or votos_actuales_s != votos_s_ant:
                panel_alertas.error(f"🔔 ¡NUEVA ACTUALIZACIÓN DE VOTOS DETECTADA! ({registro['Fecha_Consulta']})", icon="🚨")
                emitir_alerta_web()
            else:
                panel_alertas.info("Sin cambios en los resultados desde la última lectura.")
                
        st.session_state['votos_k_ant'] = votos_actuales_k
        st.session_state['votos_s_ant'] = votos_actuales_s

fig, df_historico = generar_grafico()

with panel_metricas:
    st.subheader(f"Última lectura: {st.session_state['ultima_actualizacion']}")
    if df_historico is not None and not df_historico.empty:
        col1, col2, col3 = st.columns(3)
        
        votos_k = df_historico['Votos_Keiko'].iloc[-1]
        votos_s = df_historico['Votos_Sanchez'].iloc[-1]
        pct_k = df_historico['% Keiko'].iloc[-1]
        pct_s = df_historico['% Sanchez'].iloc[-1]
        
        diferencia = abs(votos_k - votos_s)
        lider = "Keiko" if votos_k > votos_s else "Sánchez"
        
        col1.metric("Keiko Fujimori", f"{votos_k:,} votos", f"{pct_k:.3f}%")
        col2.metric("Sánchez", f"{votos_s:,} votos", f"{pct_s:.3f}%")
        col3.metric("Líder Actual", lider, f"Ventaja: {diferencia:,} votos")
        
with panel_grafico:
    if fig:
        st.pyplot(fig)
    else:
        st.warning("Aún no hay suficientes datos para generar el gráfico histórico.")

time.sleep(intervalo * 60)
st.rerun()