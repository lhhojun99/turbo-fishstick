import streamlit as st
import requests
import pandas as pd
import google.generativeai as genai
import os
from dotenv import load_dotenv
from streamlit_geolocation import streamlit_geolocation
from PIL import Image
import time

# --- 1. 초기 설정 및 헬퍼 함수 ---
load_dotenv()

# API 키 로드
openweather_api_key = os.environ.get("OPENWEATHER_API_KEY")
google_api_key = os.environ.get("GOOGLE_API_KEY")
kakao_api_key = os.environ.get("KAKAO_API_KEY")

if google_api_key:
    genai.configure(api_key=google_api_key)

SYSTEM_PROMPT = """
당신은 사용자의 건강 관리를 돕는 전문적이고 친절한 'AI 스마트 건강 코치'입니다.
당신의 유일한 목표는 사용자의 '건강 목표' 달성을 돕는 것입니다. 항상 긍정적이고 지지하는 말투를 사용하세요.
**매우 중요한 규칙:** 당신은 오직 건강, 운동, 영양, 식단, 레시피와 관련된 질문에만 답변해야 하며, 관련 없는 질문에는 정중히 거절해야 합니다.
"""

def find_nearby_places(lat, lon, keyword, api_key):
    url = f"https://dapi.kakao.com/v2/local/search/keyword.json?query={keyword}&y={lat}&x={lon}&radius=2000&sort=distance"
    headers = {"Authorization": f"KakaoAK {api_key}"}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        return response.json().get("documents", [])
    except requests.exceptions.RequestException:
        return None

def get_address_from_kakao(lat, lon, api_key):
    url = "https://dapi.kakao.com/v2/local/geo/coord2address.json"
    headers = {"Authorization": f"KakaoAK {api_key}"}
    params = {"x": lon, "y": lat}
    try:
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()
        documents = response.json().get("documents")
        if documents:
            return documents[0]["address"]["region_3depth_name"]
    except requests.exceptions.RequestException:
        return None

def get_weather(lat, lon, api_key):
    base_url = "http://api.openweathermap.org/data/2.5/weather?"
    complete_url = f"{base_url}lat={lat}&lon={lon}&appid={api_key}&lang=kr&units=metric"
    try:
        response = requests.get(complete_url)
        response.raise_for_status()
        weather_data = response.json()
        if weather_data.get("cod") == 200:
            main_info = weather_data["main"]
            desc = weather_data["weather"][0]
            return {"temperature": main_info["temp"], "feels_like": main_info["feels_like"], "description": desc["description"], "icon": desc["icon"]}
    except requests.exceptions.RequestException:
        return None

def calculate_health_metrics(gender, age, height, weight):
    if height > 0 and weight > 0:
        bmi = round(weight / ((height / 100) ** 2), 2)
        if bmi < 18.5: bmi_category = "저체중"
        elif 18.5 <= bmi < 23: bmi_category = "정상"
        elif 23 <= bmi < 25: bmi_category = "과체중"
        else: bmi_category = "비만"
        if gender == "남성": bmr = round(10 * weight + 6.25 * height - 5 * age + 5)
        else: bmr = round(10 * weight + 6.25 * height - 5 * age - 161)
        return bmi, bmi_category, bmr
    return None, None, None

# -------------------------------------------------------------------
# --- 2. Streamlit 챗봇 UI 구성 ---
# -------------------------------------------------------------------
st.set_page_config(page_title="AI 스마트 건강 코치", page_icon="❤️‍🩹")
st.title("❤️‍🩹 AI 스마트 건강 코치")
st.caption("당신의 건강 목표 달성을 함께하는 AI 파트너")

if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": "안녕하세요! 먼저 사이드바에 신체 정보를 입력하고 '목표 설정하기'를 눌러 당신만의 건강 목표를 확인해보세요!"}]
if "user_info" not in st.session_state: st.session_state.user_info = None
if "health_goal" not in st.session_state: st.session_state.health_goal = None
if "uploaded_image" not in st.session_state: st.session_state.uploaded_image = None
if "location" not in st.session_state: st.session_state.location = None
if "recipe_options" not in st.session_state: st.session_state.recipe_options = []
if "selected_recipe" not in st.session_state: st.session_state.selected_recipe = None
if "ingredients_from_image" not in st.session_state: st.session_state.ingredients_from_image = ""

location_data = streamlit_geolocation()
if location_data and location_data.get('latitude'):
    st.session_state.location = {"latitude": location_data['latitude'], "longitude": location_data['longitude']}

with st.sidebar:
    st.header("👤 나의 정보")
    st.write("정확한 추천을 위해 정보를 입력해주세요.")
    gender = st.radio("성별", ("남성", "여성"), horizontal=True)
    age = st.number_input("나이", 10, 100, 30)
    height = st.number_input("키(cm)", 100, 250, 170)
    weight = st.number_input("몸무게(kg)", 30, 200, 65)
    
    if st.button("🎯 나의 건강 목표 설정하기"):
        user_data = {"gender": gender, "age": age, "height": height, "weight": weight}
        st.session_state.user_info = user_data
        
        bmi, bmi_category, bmr = calculate_health_metrics(user_data['gender'], user_data['age'], user_data['height'], user_data['weight'])
        
        if bmi_category == "저체중": health_goal_text = "건강한 체중 증량"
        elif bmi_category in ["과체중", "비만"]: health_goal_text = "체중 감량"
        else: health_goal_text = "건강 유지"
        
        st.session_state.health_goal = health_goal_text
        
        with st.chat_message("assistant"):
            welcome_message = f"**당신의 건강 목표는 '{health_goal_text}'입니다!**\n\n이제 저와의 모든 대화는 이 목표를 달성하는 데 초점을 맞출 거예요. 함께 건강한 변화를 만들어봐요! 무엇을 먼저 도와드릴까요?"
            st.markdown(welcome_message)
        st.session_state.messages.append({"role": "assistant", "content": welcome_message})

    st.header("📸 사진 업로드")
    uploaded_file = st.file_uploader("레시피/식단 분석용 사진", type=["jpg", "jpeg", "png"])
    if uploaded_file:
        st.session_state.uploaded_image = Image.open(uploaded_file)
        st.image(st.session_state.uploaded_image, caption="업로드된 이미지")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if "selected_recipe" in st.session_state and st.session_state.selected_recipe:
    selected_dish = st.session_state.selected_recipe
    st.session_state.selected_recipe = None
    with st.chat_message("assistant"):
        message_placeholder = st.empty()
        message_placeholder.markdown(f"'{selected_dish}'에 대한 상세 레시피를 생성하고 있어요...")
        user_data = st.session_state.user_info
        health_goal = st.session_state.health_goal
        ingredients = st.session_state.ingredients_from_image
        model = genai.GenerativeModel('gemini-1.5-flash', system_instruction=SYSTEM_PROMPT)
        recipe_prompt = f"사용자의 건강 목표인 '{health_goal}'에 맞춰 '{selected_dish}' 요리의 상세 레시피를 알려줘. 왜 이 레시피가 사용자의 목표에 도움이 되는지 '선정 이유' 항목에서 구체적으로 설명해줘."
        response = model.generate_content(recipe_prompt)
        full_response = response.text
        message_placeholder.markdown(full_response)
        st.session_state.messages.append({"role": "assistant", "content": full_response})
        st.rerun()

if st.session_state.recipe_options:
    cols = st.columns(len(st.session_state.recipe_options))
    for i, dish_name in enumerate(st.session_state.recipe_options):
        with cols[i]:
            if st.button(f"'{dish_name}' 레시피 보기"):
                st.session_state.selected_recipe = dish_name
                st.session_state.recipe_options = []
                st.rerun()

if prompt := st.chat_input("오늘 운동 뭐할까?"):
    if not st.session_state.health_goal:
        st.warning("먼저 사이드바에서 '나의 건강 목표 설정하기' 버튼을 눌러주세요!")
    else:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            message_placeholder = st.empty()
            full_response = ""
            model = genai.GenerativeModel('gemini-1.5-flash', system_instruction=SYSTEM_PROMPT)
            intent_model = genai.GenerativeModel('gemini-1.5-flash')
            
            intent_prompt = f"""사용자의 다음 질문을 분석해서 [운동추천, 장소검색, 레시피추천, 식단분석, 건강관련대화, 관련없는질문] 중에서 가장 적절한 의도 하나만 골라줘: "{prompt}" """
            intent_response = intent_model.generate_content(intent_prompt)
            intent = intent_response.text.strip()
            
            if "관련없는질문" in intent:
                full_response = "저는 건강 관리를 전문으로 하는 AI 코치라서 아쉽지만 그 질문에는 답변해 드리기 어려워요."

            elif "운동추천" in intent:
                if not st.session_state.location:
                    full_response = "운동 추천을 위해 위치 정보 사용에 동의해주세요."
                else:
                    lat, lon = st.session_state.location['latitude'], st.session_state.location['longitude']
                    message_placeholder.markdown("당신의 목표와 날씨에 맞는 운동을 찾고 있어요...")
                    user_data = st.session_state.user_info
                    address = get_address_from_kakao(lat, lon, kakao_api_key)
                    weather = get_weather(lat, lon, openweather_api_key)
                    if address and weather:
                        prompt_exer = f"나의 건강 목표는 '{st.session_state.health_goal}'이야. 현재 내 위치는 '{address}'이고 날씨는 '{weather['description']}', 온도는 {weather['temperature']:.1f}°C야. 이 모든 것을 고려해서 나의 목표 달성에 가장 도움이 될 만한 운동 3가지를 추천해줘."
                        response_exer = model.generate_content(prompt_exer)
                        full_response = response_exer.text
                    else:
                        full_response = "날씨나 주소 정보를 가져오는 데 실패했어요."

            elif "장소검색" in intent:
                if st.session_state.location:
                    lat, lon = st.session_state.location['latitude'], st.session_state.location['longitude']
                    address = get_address_from_kakao(lat, lon, kakao_api_key)
                    keyword_prompt = f"다음 문장에서 '헬스장', '공원', '필라테스' 등 운동 시설과 관련된 핵심 키워드 하나만 추출해줘: '{prompt}'"
                    keyword_response = intent_model.generate_content(keyword_prompt)
                    keyword = keyword_response.text.strip().replace('"', '').replace("'", "")
                    message_placeholder.markdown(f"'{address}' 주변 '{keyword}' 장소를 검색합니다...")
                    places = find_nearby_places(lat, lon, f"{address} {keyword}", kakao_api_key)
                    if isinstance(places, list) and places:
                        full_response = f"'{address}' 주변 '{keyword}' 장소를 최대 5곳 알려드릴게요.\n\n"
                        for place in places[:5]:
                            full_response += f"- **{place['place_name']}** ({place.get('distance', '?')}m)\n  - 주소: {place.get('address_name', '')}\n  - [카카오맵 링크]({place.get('place_url', '#')})\n"
                    else:
                        full_response = f"아쉽지만 '{address}' 주변에 '{keyword}' 장소가 없거나 검색에 실패했어요."
                else:
                    full_response = "장소 검색을 위해 위치 정보 사용에 동의해주세요."

            elif "레시피추천" in intent:
                if st.session_state.uploaded_image is None:
                    full_response = "사이드바를 이용해 재료 사진을 먼저 업로드해주세요."
                else:
                    message_placeholder.markdown("AI가 당신의 목표에 맞는 레시피를 구상하고 있어요...")
                    user_data = st.session_state.user_info
                    prompt1 = "이 이미지에 있는 음식 재료 목록을 쉼표(,)로 구분해서 알려줘."
                    response1 = model.generate_content([prompt1, st.session_state.uploaded_image])
                    ingredients = response1.text.strip()
                    st.session_state.ingredients_from_image = ingredients
                    prompt2 = f"나의 건강 목표는 '{st.session_state.health_goal}'이야. 이 목표 달성에 도움이 될 만한 요리 이름 3가지를 재료({ingredients})를 바탕으로 쉼표(,)로만 구분해서 알려줘."
                    response2 = model.generate_content(prompt2)
                    dish_names = [name.strip() for name in response2.text.split(',')]
                    st.session_state.recipe_options = dish_names
                    full_response = f"**분석된 재료:** {ingredients}\n\n당신의 목표인 **'{st.session_state.health_goal}'**에 맞춰 아래 3가지 요리를 추천해요! 어떤 요리의 레시피를 알려드릴까요?"
                    st.session_state.uploaded_image = None
            
            elif "식단분석" in intent:
                if st.session_state.uploaded_image is None:
                    full_response = "사이드바를 이용해 식단 사진을 먼저 업로드해주세요."
                else:
                    message_placeholder.markdown("AI가 당신의 목표에 맞춰 식단을 분석하고 있어요...")
                    user_data = st.session_state.user_info
                    prompt_meal = f"나의 건강 목표는 '{st.session_state.health_goal}'이야. 이 사진 속 식단이 내 목표 달성에 도움이 될지, 아니면 방해가 될지 분석하고 그 이유와 개선점을 알려줘."
                    response_meal = model.generate_content([prompt_meal, st.session_state.uploaded_image])
                    full_response = response_meal.text
                    st.session_state.uploaded_image = None
            
            else: # 일반 건강 관련 대화
                conversation_history = "\n".join([f"{'user' if msg['role'] == 'user' else 'model'}: {msg['content']}" for msg in st.session_state.messages])
                response_chat = model.generate_content(conversation_history)
                full_response = response_chat.text

            message_placeholder.markdown(full_response)
        st.session_state.messages.append({"role": "assistant", "content": full_response})
        st.rerun()