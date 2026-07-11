import streamlit as st
import pandas as pd
import time
import os
import concurrent.futures
from PIL import Image
import io
import fal_client

# Cấu hình giao diện Streamlit chuyên nghiệp
st.set_page_config(
    page_title="AI Batch Media Producer Pro",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Thêm CSS tùy chỉnh cho giao diện tối giản, hiện đại giống như các công cụ chuyên nghiệp
st.markdown("""
    <style>
    .main { background-color: #fafafa; }
    .stButton>button { width: 100%; border-radius: 6px; font-weight: 600; }
    .status-box { padding: 15px; border-radius: 6px; background-color: #f0f2f6; margin-bottom: 10px; }
    h1, h2, h3 { color: #1e293b; font-family: 'Inter', sans-serif; }
    </style>
""", unsafe_allow_html=True)

st.title("🎬 AI Batch Media Producer (Production-Ready)")
st.write("Hệ thống tự động hóa tạo ảnh/video hàng loạt, giữ nguyên tính nhất quán của Nhân vật chính và Nhân vật phụ qua API.")

# --- KHỞI TẠO STATE ---
if 'processed_results' not in st.session_state:
    st.session_state.processed_results = []
if 'is_running' not in st.session_state:
    st.session_state.is_running = False

# --- THANH BÊN: CẤU HÌNH NHÂN VẬT & API ---
with st.sidebar:
    st.header("🔑 Cấu hình Hệ thống")
    
    # Người dùng nhập API Key của Fal.ai
    fal_api_key = st.text_input("Fal.ai API Key", type="password", help="Lấy key từ nền tảng fal.ai để chạy ngầm ứng dụng")
    if fal_api_key:
        os.environ["FAL_KEY"] = fal_api_key
        
    st.markdown("---")
    st.header("👤 Nhân Vật Tham Chiếu")
    st.caption("Tải ảnh rõ mặt, trang phục đặc trưng để AI trích xuất đặc điểm nhận dạng (IP-Adapter).")
    
    main_char_file = st.file_uploader("📸 Nhân vật chính (Main Character)", type=["png", "jpg", "jpeg"])
    if main_char_file:
        st.image(main_char_file, caption="Nhân vật chính được nạp", use_container_width=True)
        
    sub_char_file = st.file_uploader("👥 Nhân vật phụ (Side Character)", type=["png", "jpg", "jpeg"])
    if sub_char_file:
        st.image(sub_char_file, caption="Nhân vật phụ được nạp", use_container_width=True)

    st.markdown("---")
    st.header("⚙️ Cấu hình Model đầu ra")
    output_type = st.selectbox("Định dạng đầu ra", ["Tạo Ảnh Hàng Loạt (Flux + IP-Adapter)", "Tạo Video Hàng Loạt (Kling / Luma AI)"])
    aspect_ratio = st.selectbox("Tỷ lệ khung hình (Aspect Ratio)", ["16:9", "1:1", "9:16"], index=0)

# --- VÙNG CHÍNH: NẠP PROMPT HÀNG LOẠT ---
st.header("📝 Nạp Danh Sách Prompt Kịch Bản")

input_method = st.radio("Chọn phương thức nạp kịch bản:", ["Nhập danh sách bằng văn bản (Mỗi dòng 1 cảnh)", "Tải file Excel / CSV kịch bản"])

prompts_list = []

if input_method == "Nhập danh sách bằng văn bản (Mỗi dòng 1 cảnh)":
    bulk_text = st.text_area(
        "Nhập danh sách prompt kịch bản tại đây (Sử dụng từ khóa [Main] và [Sub] để định danh nhân vật):",
        height=200,
        placeholder="[Main] mặc áo khoác xanh đang đi bộ dưới trời mưa tại Seoul\n[Main] và [Sub] đang tranh luận căng thẳng trong phòng làm việc của tập đoàn Samsung"
    )
    if bulk_text:
        prompts_list = [line.strip() for line in bulk_text.split("\n") if line.strip()]

else:
    uploaded_file = st.file_uploader("Chọn file kịch bản của bạn (.csv, .xlsx)", type=["csv", "xlsx"])
    if uploaded_file:
        try:
            if uploaded_file.name.endswith(".csv"):
                df = pd.read_csv(uploaded_file)
            else:
                df = pd.read_excel(uploaded_file)
            
            st.write("📊 Bản xem trước dữ liệu kịch bản tải lên:")
            st.dataframe(df.head(5))
            
            column_name = st.selectbox("Chọn cột chứa nội dung Prompt kịch bản:", df.columns)
            prompts_list = df[column_name].dropna().tolist()
        except Exception as e:
            st.error(f"Lỗi khi đọc file kịch bản: {e}")

# --- LOGIC XỬ LÝ HÀNG LOẠT QUA API ---
def process_single_scene(index, prompt, main_url, sub_url, output_type, aspect_ratio):
    try:
        final_prompt = prompt
        control_images = []
        
        if main_url:
            final_prompt = final_prompt.replace("[Main]", "the main character with exact facial features from reference image")
            control_images.append({"image_url": main_url, "weight": 0.85})
        if sub_url:
            final_prompt = final_prompt.replace("[Sub]", "the second character with features from secondary reference image")
            control_images.append({"image_url": sub_url, "weight": 0.75})
            
        if output_type == "Tạo Ảnh Hàng Loạt (Flux + IP-Adapter)":
            handler = fal_client.submit(
                "fal-ai/flux/ip-adapter",
                arguments={
                    "prompt": final_prompt,
                    "reference_images": control_images,
                    "aspect_ratio": aspect_ratio,
                    "num_inference_steps": 30,
                    "enable_safety_checker": False
                }
            )
            result = handler.get()
            return {"index": index, "prompt": prompt, "status": "Success", "url": result['images'][0]['url'], "type": "image"}
            
        else:
            img_handler = fal_client.submit(
                "fal-ai/flux/ip-adapter",
                arguments={"prompt": final_prompt, "reference_images": control_images, "aspect_ratio": aspect_ratio}
            )
            img_result = img_handler.get()
            base_image_url = img_result['images'][0]['url']
            
            video_handler = fal_client.submit(
                "fal-ai/kling-video/v2/image-to-video",
                arguments={
                    "prompt": f"Professional cinematic flow, 8k resolution, smooth camera movement, matching the scene: {final_prompt}",
                    "image_url": base_image_url,
                    "duration": 5,
                    "aspect_ratio": aspect_ratio
                }
            )
            video_result = video_handler.get()
            return {"index": index, "prompt": prompt, "status": "Success", "url": video_result['video']['url'], "type": "video"}
            
    except Exception as e:
        return {"index": index, "prompt": prompt, "status": "Failed", "error": str(e)}

# --- NÚT BẮT ĐẦU CHẠY HÀNG LOẠT ---
if st.button("🚀 BẮT ĐẦU BẢN THƯƠNG MẠI TỰ ĐỘNG HÀNG LOẠT", type="primary"):
    if not fal_api_key:
        st.error("❌ Vui lòng cung cấp Fal.ai API Key ở thanh bên để kích hoạt kết nối server AI.")
    elif not main_char_file:
        st.error("❌ Vui lòng tải lên ít nhất một bức ảnh Nhân vật chính làm tham chiếu gốc.")
    elif not prompts_list:
        st.error("❌ Danh sách prompt kịch bản trống. Vui lòng nhập dữ liệu.")
    else:
        st.session_state.is_running = True
        st.session_state.processed_results = []
        
        with st.spinner("🔄 Đang tải ảnh tham chiếu lên CDN máy chủ AI..."):
            try:
                main_bytes = main_char_file.getvalue()
                main_url = fal_client.upload(main_bytes, "image/jpeg")
                
                sub_url = None
                if sub_char_file:
                    sub_bytes = sub_char_file.getvalue()
                    sub_url = fal_client.upload(sub_bytes, "image/jpeg")
            except Exception as e:
                st.error(f"Lỗi khi đồng bộ ảnh lên hệ thống đám mây: {e}")
                st.session_state.is_running = False
        
        if st.session_state.is_running:
            total_scenes = len(prompts_list)
            st.info(f"⚡ Bắt đầu khởi chạy song song {total_scenes} phân cảnh...")
            
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                futures = [
                    executor.submit(process_single_scene, i, prompt, main_url, sub_url, output_type, aspect_ratio)
                    for i, prompt in enumerate(prompts_list)
                ]
                
                completed = 0
                for future in concurrent.futures.as_completed(futures):
                    res = future.result()
                    st.session_state.processed_results.append(res)
                    completed += 1
                    
                    progress_bar.progress(completed / total_scenes)
                    status_text.markdown(f"✅ **Đã hoàn thành phân cảnh:** {completed}/{total_scenes}")
            
            st.balloons()
            st.success("🎉 Đã xuất bản thành công toàn bộ danh sách media hàng loạt!")
            st.session_state.is_running = False

# --- KHU VỰC HIỂN THỊ KẾT QUẢ ---
if st.session_state.processed_results:
    st.markdown("---")
    st.header("📦 Thư Viện Kết Quả Thành Phẩm")
    
    sorted_results = sorted(st.session_state.processed_results, key=lambda x: x['index'])
    
    for item in sorted_results:
        with st.container():
            st.markdown(f"<div class='status-box'><strong>Cảnh {item['index'] + 1}:</strong> {item['prompt']}</div>", unsafe_allow_html=True)
            
            if item['status'] == "Success":
                if item['type'] == "image":
                    st.image(item['url'], width=640, caption=f"Thành phẩm Cảnh {item['index'] + 1}")
                    st.markdown(f"[📥 Tải xuống hình ảnh]({item['url']})")
                else:
                    st.video(item['url'])
                    st.markdown(f"[📥 Tải xuống Video]({item['url']})")
            else:
                st.error(f"❌ Xử lý thất bại. Lỗi: {item['error']}")
            st.markdown("<br>", unsafe_allow_html=True)
