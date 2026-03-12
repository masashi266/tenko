import streamlit as st
from deepface import DeepFace
import os
from PIL import Image
import numpy as np
import pandas as pd
import sqlite3
import os
import whisper
import sounddevice as sd
from scipy.io.wavfile import write
from gtts import gTTS
from pygame import mixer
import time
from datetime import datetime

def verify_face(temp_image_path):
    """DeepFaceを使用してフォルダ内の画像と照合する"""
    try:
        # フォルダ内から一致する画像を検索
        # model_name="GhostFaceNet" や "Facenet512" なども指定可能
        results = DeepFace.find(
            img_path=temp_image_path,
            db_path=IMAGE_DIR,
            model_name="VGG-Face",
            enforce_detection=False,
            detector_backend="opencv"
        )
        
        # 照合結果(DataFrame)を取得
        if len(results) > 0 and not results[0].empty:
            # 最も一致度が高い画像のパスを取得
            matched_path = results[0].iloc[0]['identity']
            # パスからファイル名のみ取得（拡張子なし）
            file_name = os.path.splitext(os.path.basename(matched_path))[0]
            return file_name
        return None
    except Exception as e:
        st.error(f"エラーが発生しました: {e}")
        return None
    
# Whisperモデルのロード (base, tiny, smallなど)
model = whisper.load_model("base")

def speak(text):
    """テキストを音声に変換して再生"""
    #st.write(f"安全管理者: {text}")
    tts = gTTS(text=text, lang='ja')
    tts.save("temp.mp3")
    
    mixer.init()
    mixer.music.load("temp.mp3")
    mixer.music.play()
    while mixer.music.get_busy():
        time.sleep(0.1)
    mixer.quit()
    os.remove("temp.mp3")

def main():

    st.title('自動点呼システム')
    
    tab = st.tabs(['照合','個人登録'])

    with tab[0]:
        col = st.columns([1,2,3])
        with col[1]:

            def reset():
                st.session_state.camera_key +=1

            if "camera_key" not in st.session_state:
                st.session_state.camera_key = 0

            captured_img = st.camera_input("Take Photo　⇒　点呼スタート！",key=f"camera_{st.session_state.camera_key}")

            if captured_img:
                # DeepFaceはファイルパスを引数に取るため、一時的に保存
                temp_path = "temp_capture.jpg"
                with open(temp_path, "wb") as f:
                    f.write(captured_img.getbuffer())

                with st.spinner("データベースと照合中..."):
                    
                    user_id = verify_face(temp_path)
                    
                    if user_id:
                        conn = sqlite3.connect('tenkodb.db')
                        df = pd.read_sql_query('select name from kojin where name_id=?',conn,params=[user_id])
                        selected_person = df['name'][0]
                        st.success(f"本人確認完了: **{selected_person}** さん")
                        st.session_state.verified = True
                        conn.close()

                        def clear():
                            st.session_state.radio_index_condition=None
                            st.session_state.radio_index_alcohol=None
                            st.session_state.spoken1 = False
                            st.session_state.spoken2 = False
                            st.session_state.spoken3 = False

                        if "radio_index_condition" not in st.session_state:
                            st.session_state.radio_index_condition=None
                        if "radio_index_alcohol" not in st.session_state:
                            st.session_state.radio_index_alcohol=None
                        if "spoken1" not in st.session_state:
                            st.session_state.spoken1 = False
                        if "spoken2" not in st.session_state:
                            st.session_state.spoken2 = False
                        if "spoken3" not in st.session_state:
                            st.session_state.spoken3 = False
                        
                        if st.session_state.spoken1 == False:    
                            speak(f"{selected_person}さん、次の質問に回答してください")
                            st.session_state.spoken1 = True

                        with col[2]:

                            q_condition = "体調はいかがですか？"
                            if st.session_state.spoken2 == False:
                                
                                speak(q_condition)
                                st.session_state.spoken2 = True
                            condition = st.radio(q_condition,['問題なし','体調が悪い'],index=st.session_state.radio_index_condition,horizontal=True)

                            q_alc = "アルコール検査の結果はいかがでしたか？"
                            if condition:
                                st.divider()
                                if st.session_state.spoken3 == False:
                                    
                                    speak(q_alc)
                                    st.session_state.spoken3 = True
                                alcohol_result = st.radio(q_alc,["正常","反応あり"],index=st.session_state.radio_index_alcohol,horizontal=True)
                                st.divider()
                                
                            if condition is not None and alcohol_result is not None:
                                if condition!="問題なし" or alcohol_result=="反応あり":
                                    speak(f"{selected_person}さん、運転は見合わせてください。運転する場合は、安全管理者の許可が必要です。")
                                    judge="運転不可"
                                    st.error(judge)
                                else:
                                    speak(f"{selected_person}さん、自動車の運転を許可します。本日も安全運転でお願いします。")
                                    
                                    judge="運転可能"
                                    st.success(judge)
                                
                                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                                file_dir = f"{save_dir}/{user_id}.jpg"
                                file_name = f"{user_id}.jpg"
                                with open(file_dir, "wb") as f:
                                    f.write(captured_img.getbuffer())

                                conn = sqlite3.connect('tenkodb.db')
                                c = conn.cursor()
                                c.execute('insert into tenko (日付,対象者,体調,アルコール,判定,timestamp) values(?,?,?,?,?,?)',(due_date,selected_person,condition,alcohol_result,judge,timestamp,))
                                conn.commit()

                                clear()

                                df = pd.read_sql_query('select * from tenko where 日付=? order by id DESC',conn,params=[due_date])
                                st.dataframe(df,width="stretch",hide_index=True,height=250)

                                conn.close()

                                # 一時ファイルの削除
                                if os.path.exists(temp_path):
                                    os.remove(temp_path)
                    
                                    reset()

                                with col[1]:
                                    if st.button('初期化して、撮影可能にする'):
                                        
                                        st.rerun()

                    else:
                        st.error('本人確認できませんでした。')
                        reset()
                        st.rerun()

    with tab[1]:

        def reset_2():
            st.session_state.camera_key_2 +=1
            st.session_state.name=""
            st.session_state.name_id=""
            

        if "camera_key_2" not in st.session_state:
            st.session_state.camera_key_2 = 0
        if "name" not in st.session_state:
            st.session_state.name=""
        if "name_id" not in st.session_state:
            st.session_state.name_id=""

        col_tab0 = st.columns(3)
        with col_tab0[0]:
            st.title('個人登録')
            name_id = st.text_input('name_id（アルファベット)',value=st.session_state.name_id)
            name = st.text_input('氏名（漢字）',value=st.session_state.name)
            if name == "" or name_id =="":
                st.error("入力は必須です!")
        with col_tab0[1]:
            photo2 = st.camera_input('個人撮影',key=f"camera2_{st.session_state.camera_key_2}")

            if photo2:

                file_dir = f"registered_faces/{name_id}.jpg"
                
                with open(file_dir, "wb") as f:
                    f.write(photo2.getbuffer())

                conn = sqlite3.connect('tenkodb.db')
                c = conn.cursor()

                c.execute('select name_id from kojin where name_id=?',(name_id,))
                pre = c.fetchone()
                if pre:
                    c.execute('update kojin set name=?,file_name=? where name_id=?',(name,file_dir,name_id,))
                    conn.commit()
                else:
                    c.execute('insert into kojin (name_id,name,file_name) values(?,?,?)',(name_id,name,file_dir,))
                    conn.commit()

                conn.close()   

            if st.button('リセット',on_click=reset_2):
                st.rerun()
                                            
st.set_page_config(layout="wide")

due_date = datetime.now().strftime("%Y-%m-%d")

folder = datetime.now().strftime("%Y%m%d")
save_dir = "captured_images/" + folder
if not os.path.exists(save_dir):
    os.makedirs(save_dir)

IMAGE_DIR = "registered_faces"  # 写真が保存されているフォルダ
# フォルダが存在しない場合は作成
if not os.path.exists(IMAGE_DIR):
    os.makedirs(IMAGE_DIR)

# ワイド画面設定
st.set_page_config(layout="wide")

# DB に接続（なければ自動で作成される）
conn = sqlite3.connect("tenkodb.db")
cur = conn.cursor()

# テーブルが存在しなければ作成
cur.execute("""
CREATE TABLE IF NOT EXISTS tenko (
    id INTEGER TEXT NOT NULL UNIQUE,
    日付 TEXT,
    対象者 TEXT,
    体調 TEXT,
    アルコール TEXT,
    判定 TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
""")

conn.commit()

cur.execute("""
CREATE TABLE IF NOT EXISTS recognition (
    id INTEGER TEXT NOT NULL UNIQUE,
    name TEXT,
    timestamp TEXT,
    日付 TEXT
)
""")

conn.commit()

cur.execute("""
CREATE TABLE IF NOT EXISTS kojin (
    id INTEGER TEXT NOT NULL UNIQUE,
    name_id TEXT,
    name TEXT,
    filename TEXT
)
""")

conn.commit()

conn.close()

if __name__ == "__main__":
    main()

