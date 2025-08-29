import streamlit as st
import requests
import pandas as pd
import google.generativeai as genai
import os
from dotenv import load_dotenv
from streamlit_geolocation import streamlit_geolocation
from PIL import Image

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
당신의 유일한 목표는 사용자가 더 건강한 삶을 살도록 돕는 것입니다. 항상 긍정적이고 지지하는 말투를 사용하세요.
**매우 중요한 규칙:** 당신은 오직 건강, 운동, 영양, 식단, 레시피와 관련된 질문에만 답변해야 하며, 관련 없는 질문에는 정중히 거절해야 합니다.
"""

def find_nearby_places(lat, lon, keyword, api_key):
    """카카오 API로 주변 장소 검색"""
    url = f"https://dapi.kakao.com/v2/local/search/keyword.json?query={keyword}&y={lat}&x={lon}&radius=2000&sort=distance"
    headers = {"Authorization": f"KakaoAK {api_key}"}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        return response.json().get("documents", [])
    except requests.exceptions.RequestException:
        return None

def get_address_from_kakao(lat, lon, api_key):
    """카카오 API로 정확한 한글 주소 변환"""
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
    """OpenWeatherMap API로 날씨 정보 가져오기"""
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
    """건강 지표(BMI, BMR) 계산"""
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
# --- 2. Streamlit 앱 UI 구성 ---
# -------------------------------------------------------------------
st.set_page_config(page_title="AI 스마트 건강 관리 파트너", page_icon="❤️‍🩹")
st.title("❤️‍🩹 AI 스마트 건강 관리 파트너")

st.subheader("👤 먼저, 당신의 정보를 알려주세요.")
col1, col2 = st.columns(2)
with col1:
    gender = st.radio("성별", ("남성", "여성"), horizontal=True)
    height = st.number_input("키 (cm)", 100, 250, 170)
with col2:
    age = st.number_input("나이 (세)", 10, 100, 30)
    weight = st.number_input("몸무게 (kg)", 30, 200, 65)

# 세션 상태에 사용자 정보 저장
st.session_state.user_info = {"gender": gender, "age": age, "height": height, "weight": weight}

location_data = streamlit_geolocation()
lat, lon = (location_data['latitude'], location_data['longitude']) if location_data and location_data.get('latitude') is not None else (None, None)

tab1, tab2, tab3, tab4, tab5 = st.tabs(["💪 운동 추천", "🥗 주변 다이어트 식당", "✍️ AI 요리 레시피", "📸 식단 분석", "🎯 나의 건강 목표"])

# ===================================================================
# 탭 1: 운동 추천
# ===================================================================
with tab1:
    st.header("오늘 날씨에 딱 맞는 운동을 찾아보세요!")
    if lat and lon:
        st.map(pd.DataFrame({'lat': [lat], 'lon': [lon]}), zoom=15)
        if st.button("오늘의 운동 추천받기"):
            if not all([openweather_api_key, google_api_key, kakao_api_key]):
                st.error("API 키가 설정되지 않았습니다. .env 파일을 확인하세요.")
            else:
                with st.spinner("주소와 날씨를 확인하고 운동을 추천받는 중..."):
                    address = get_address_from_kakao(lat, lon, kakao_api_key)
                    weather = get_weather(lat, lon, openweather_api_key)
                    if address and weather:
                        st.session_state.exercise_address = address
                        st.session_state.exercise_weather = weather
                        model = genai.GenerativeModel('gemini-1.5-flash')
                        user_data = st.session_state.user_info
                        bmi, bmi_category, bmr = calculate_health_metrics(user_data['gender'], user_data['age'], user_data['height'], user_data['weight'])
                        prompt_exer = f"""
                        사용자 정보(성별:{user_data['gender']}, 나이:{user_data['age']}, BMI:{bmi}({bmi_category}))와 현재 날씨(위치:{address}, 날씨:{weather['description']}, 온도:{weather['temperature']:.1f}°C)를 바탕으로, 가장 적합한 운동 3가지를 추천하고 그 이유와 팁을 알려줘.
                        """
                        response = model.generate_content(prompt_exer)
                        st.session_state.exercise_recommendation = response.text
        
        if 'exercise_weather' in st.session_state:
            st.subheader(f"'{st.session_state.exercise_address}'의 현재 날씨")
            weather = st.session_state.exercise_weather
            icon_url = f"http://openweathermap.org/img/wn/{weather['icon']}@2x.png"
            c1, c2 = st.columns([0.3, 0.7])
            with c1: st.image(icon_url)
            with c2:
                st.metric("날씨", weather['description'].capitalize())
                st.metric("온도", f"{weather['temperature']:.1f}°C", f"체감: {weather['feels_like']:.1f}°C")

        if 'exercise_recommendation' in st.session_state:
            st.markdown("---")
            st.subheader("AI 운동 추천")
            st.markdown(st.session_state.exercise_recommendation)
            st.markdown("---")
            st.subheader(f"📍 '{st.session_state.exercise_address}' 주변 건강 시설 찾기")
            keywords = ["헬스장", "공원", "필라테스", "요가", "수영장"]
            cols = st.columns(len(keywords))
            for i, keyword in enumerate(keywords):
                with cols[i]:
                    if st.button(f"🔍 주변 '{keyword}' 찾기", key=f"exer_search_{keyword}"):
                        with st.spinner(f"'{keyword}' 장소를 찾는 중..."):
                            places = find_nearby_places(lat, lon, f"{st.session_state.exercise_address} {keyword}", kakao_api_key)
                            st.session_state[f'places_{keyword}'] = places
            
            for keyword in keywords:
                if f'places_{keyword}' in st.session_state:
                    places = st.session_state[f'places_{keyword}']
                    if places:
                        with st.expander(f"'{keyword}' 검색 결과 ({len(places)}곳)", expanded=False):
                            for place in places[:5]:
                                st.markdown(f"**{place['place_name']}** ({place.get('distance', '?')}m)")
                                st.caption(f"{place.get('address_name', '')} | [카카오맵]({place.get('place_url', '#')})")
    else:
        st.info("운동 추천을 받으려면 위치 정보 제공에 동의해주세요.")

# ===================================================================
# 탭 2: 주변 다이어트 식당
# ===================================================================
with tab2:
    st.header("내 주변의 건강한 맛집을 찾아보세요!")
    if lat and lon:
        address = get_address_from_kakao(lat, lon, kakao_api_key) or "현재 위치"
        st.info(f"'{address}' 주변의 다이어트 식당을 검색합니다.")
        
        search_keywords = ["샐러드", "포케", "키토 김밥", "비건 식당"]
        cols = st.columns(len(search_keywords))
        for i, keyword in enumerate(search_keywords):
            with cols[i]:
                if st.button(f"🥗 주변 '{keyword}' 찾기", key=f"food_search_{keyword}"):
                    with st.spinner(f"'{keyword}' 맛집을 찾는 중..."):
                        places = find_nearby_places(lat, lon, f"{address} {keyword}", kakao_api_key)
                        if places:
                            st.subheader(f"'{keyword}' 검색 결과")
                            for place in places[:5]:
                                st.markdown(f"**{place['place_name']}** ({place.get('distance', '?')}m)")
                                st.caption(f"{place.get('address_name', '')} | [카카오맵]({place.get('place_url', '#')})")
                        else:
                            st.warning(f"주변에 '{keyword}' 맛집이 없습니다.")
    else:
        st.info("주변 식당을 찾으려면 위치 정보 제공에 동의해주세요.")

# ===================================================================
# 탭 3: AI 요리 레시피
# ===================================================================
with tab3:
    st.header("재료 사진으로 맞춤 레시피를 받아보세요!")
    uploaded_file_recipe = st.file_uploader("분석할 음식 재료 사진", type=["jpg", "jpeg", "png"], key="recipe_uploader")

    if uploaded_file_recipe is not None:
        image = Image.open(uploaded_file_recipe)
        st.image(image, "업로드된 이미지", use_column_width=True)

        if st.button("이 재료로 레시피 추천받기", key="get_recipe_button"):
            with st.spinner("AI가 레시피를 구상하는 중..."):
                model = genai.GenerativeModel('gemini-1.5-flash')
                prompt1 = "이 이미지에 있는 음식 재료 목록을 쉼표(,)로 구분해서 알려줘."
                response1 = model.generate_content([prompt1, image])
                ingredients = response1.text.strip()
                st.info(f"**분석된 재료:** {ingredients}")

                user_data = st.session_state.user_info
                bmi, bmi_category, bmr = calculate_health_metrics(user_data['gender'], user_data['age'], user_data['height'], user_data['weight'])
                prompt2 = f"""
                사용자 정보(BMR:{bmr}kcal, BMI:{bmi}({bmi_category}))와 재료({ingredients})를 바탕으로, 건강 레시피를 최소 3개 이상 추천하고, 각 레시피의 이름, 간단한 설명, 예상 칼로리, 조리법을 명확히 구분해서 알려줘.
                """
                response2 = model.generate_content(prompt2)
                st.markdown("---")
                st.subheader("🥗 AI 맞춤 레시피")
                st.markdown(response2.text)

# ===================================================================
# 탭 4: 식단 분석
# ===================================================================
with tab4:
    st.header("오늘 먹은 식단을 분석해 보세요!")
    uploaded_file_meal = st.file_uploader("분석할 식단 사진", type=["jpg", "jpeg", "png"], key="meal_uploader")

    if uploaded_file_meal is not None:
        image = Image.open(uploaded_file_meal)
        st.image(image, "업로드된 식단 사진", use_column_width=True)

        if st.button("이 식단 분석하기", key="analyze_meal_button"):
            with st.spinner("AI가 식단을 분석하고 있어요..."):
                model = genai.GenerativeModel('gemini-1.5-flash')
                user_data = st.session_state.user_info
                bmi, bmi_category, bmr = calculate_health_metrics(user_data['gender'], user_data['age'], user_data['height'], user_data['weight'])
                prompt_meal = f"""
                당신은 식단 분석 전문 영양사입니다. 사진 속 음식과 사용자 정보(BMI: {bmi}({bmi_category}))를 바탕으로, 칼로리 대신 영양 균형에 초점을 맞춰 식단을 정성적으로 분석하고 개선점을 제안해주세요.
                """
                response_meal = model.generate_content([prompt_meal, image])
                st.markdown("---")
                st.markdown(response_meal.text)

# ===================================================================
# 탭 5: 나의 건강 목표
# ===================================================================
with tab5:
    st.header("나의 건강 목표 설정하기")
    st.write("현재 신체 정보를 바탕으로 건강한 목표 체중을 설정하고 AI의 조언을 받아보세요.")

    user_data = st.session_state.user_info
    if user_data:
        bmi, bmi_category, bmr = calculate_health_metrics(user_data['gender'], user_data['age'], user_data['height'], user_data['weight'])
        st.metric("나의 현재 BMI", f"{bmi} ({bmi_category})")

        if st.button("내 목표 체중 알아보기"):
            with st.spinner("AI가 당신을 위한 건강 목표를 설정하고 있어요..."):
                height_m = user_data['height'] / 100
                target_bmi = 22.9
                target_weight = round(target_bmi * (height_m ** 2), 1)
                weight_to_lose = round(user_data['weight'] - target_weight, 1)

                model = genai.GenerativeModel('gemini-1.5-flash', system_instruction=SYSTEM_PROMPT)
                goal_prompt = f"""
                사용자(현재 체중: {user_data['weight']}kg, BMI: {bmi}({bmi_category}))의 건강 목표(목표 체중: {target_weight}kg, 감량/증량 목표: {abs(weight_to_lose)}kg)를 설정하고, 이 목표가 왜 좋은지, 그리고 달성을 위한 현실적인 식단/운동 팁을 각각 1가지씩 포함하여 친절하고 동기부여가 되는 메시지를 작성해줘.
                """
                response = model.generate_content(goal_prompt)
                st.markdown("---")
                st.markdown(response.text)
    else:
        st.warning("사이드바에 신체 정보를 먼저 입력해주세요.")