import glob
from PIL import Image
import random
import os
import time
import timm
import numpy as np
import torch
from torchvision import datasets, transforms
import traceback
import requests
from requests.auth import HTTPDigestAuth
import xml.etree.ElementTree as ET
import xmltodict
import json
import logging.handlers
import paho.mqtt.client as mqtt
import ssl

###############################################
#               Logger Setting                #
###############################################
logger = logging.getLogger()
logger.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
os.makedirs('./logs',exist_ok=True)
log_fileHandler = logging.handlers.RotatingFileHandler(
    filename=f"./logs/cup_detection.log",
    maxBytes=1024000,
    backupCount=3,
    mode='a')

log_fileHandler.setFormatter(formatter)
logger.addHandler(log_fileHandler)

RESULT_FOLDER = './cup_detection_img'

###################################################
#                   PTZ cam                       #
###################################################

class PTZ_cam():
    def __init__(self):
        # 카메라 정보
        self.config = self.set_config()

        self.target_pan = self.config["target_pan"]
        self.target_tilt = self.config["target_tilt"]
        self.target_zoom = self.config["target_zoom"] 
        self.return_pan = self.config["return_pan"]
        self.return_tilt = self.config["return_tilt"]
        self.return_zoom = self.config["return_zoom"]

        self.nvr_ip = self.config["nvr_ip"] # nvr ip
        self.username = self.config["username"]   # 사용자 이름
        self.password =  self.config["password"]   # 비밀번호
        self.cam_ip = self.search_ptz_ip() # 카메라 IP 찾기
        
        self.cap_url = f"http://{self.cam_ip}/ISAPI/Streaming/channels/1/picture"
        self.status_url = f"http://{self.cam_ip}/ISAPI/PTZCtrl/channels/1/status"
        self.set_url = f"http://{self.cam_ip}/ISAPI/PTZCtrl/channels/1/absolute"
        self.auth = HTTPDigestAuth(self.username, self.password)


    def search_ptz_ip(self):
        try:
            API_URL = f"http://{self.nvr_ip}/ISAPI/ContentMgmt/InputProxy/channels"
            response = requests.get(API_URL, auth=HTTPDigestAuth(self.username, self.password))
            if response.status_code == 200:
                # XML 파싱
                root = ET.fromstring(response.text)

                # 네임스페이스 추출
                namespace = {'hik': 'http://www.hikvision.com/ver20/XMLSchema'}
                channel = root.findall(".//hik:InputProxyChannel", namespace)[0]
                channel_id = channel.find("hik:id", namespace).text
                ip_element = channel.find(".//hik:ipAddress", namespace)
                if ip_element is not None:
                    camera_ip = ip_element.text
                    logger.info(f"채널 {channel_id}: 카메라 IP - {camera_ip}")
                    return camera_ip
                else:
                    logger.info(f"채널 {channel_id}: IP 주소 없음")
                    return None
                
            else:
                logger.info(f"CH1 PTZ IP 검색 실패: {response.status_code}")
                logger.info(response.text)
                return None

        except Exception as e:
            logger.info(traceback.format_exc())
            return None

    def set_config(self):
        with open('./configs/config_cup_detect.json', 'r') as f:
            data = json.load(f)
        return data

    def get_ptz_status(self):
    # 현재 PTZ cam의 pan, tilt, zoom 수치를 반환하는 함수
        try:
            response = requests.get(self.status_url, auth=self.auth)
            response.raise_for_status()
            status = xmltodict.parse(response.text)  # convert xml to dict
            
            pan = status['PTZStatus']['AbsoluteHigh']['azimuth']
            tilt = status['PTZStatus']['AbsoluteHigh']['elevation']
            zoom = status['PTZStatus']['AbsoluteHigh']['absoluteZoom']
            #print(f"현재 PTZ 상태: Pan={pan}, Tilt={tilt}, Zoom={zoom}")
            return pan, tilt, zoom
        except:
            logger.info(traceback.format_exc())
            return None, None, None

        
    def return_ptz(self):
    # PTZ cam의 pan, tilt, zoom을 기본 셋팅으로 돌려놓는 함수
        try:
            # PTZ 값 설정
            pan = self.return_pan  # azimuth (pan)
            tilt = self.return_tilt  # elevation (tilt)
            zoom = self.return_zoom   # absoluteZoom

            xml_data = f"""<PTZData>
                    <AbsoluteHigh>
                        <azimuth>{pan}</azimuth>
                        <elevation>{tilt}</elevation>
                        <absoluteZoom>{zoom}</absoluteZoom>
                    </AbsoluteHigh>
                </PTZData>"""


            # JSON 형식으로 POST 요청을 보냄
            response = requests.put(
                self.set_url,
                auth=self.auth,
                headers={'Content-Type': 'application/xml'},
                data=xml_data
            )

            # 응답 상태 코드와 내용 출력
            logger.info(f"Response Status Code: {response.status_code}")
            #print("Response Text:", response.text)
        except:
            logger.info(traceback.format_exc())
            
    
    def init_ptz(self):
    # 카메라가 물리적으로 이동된 경우 pan. tilt, zoom 값이 실제와 달라지기 때문에 초기화 과정이 필요  
        try:
            pan_range = [0, 3550]
            tilt_range = [0, 900]
            zoom_range = [10, 40]
            target_range = ["Min", "Max"]
            for pan, tilt, zoom, target in zip(pan_range, tilt_range, zoom_range, target_range):
                xml_data = f"""<PTZData>
                        <AbsoluteHigh>
                            <azimuth>{pan}</azimuth>
                            <elevation>{tilt}</elevation>
                            <absoluteZoom>{zoom}</absoluteZoom>
                            <panSpeed>1</panSpeed>
                            <tiltSpeed>1</tiltSpeed>
                        </AbsoluteHigh>
                    </PTZData>"""
                # JSON 형식으로 POST 요청을 보냄
                response = requests.put(
                    self.set_url,
                    auth=self.auth,
                    headers={'Content-Type': 'application/xml'},
                    data=xml_data
                )
                # 응답 상태 코드와 내용 출력
                logger.info(f"Init cam({target}) Response Status Code: {response.status_code}")
                while True:
                    pan_st, tilt_st, zoom_st = self.get_ptz_status()
                    if int(pan_st) == pan and int(tilt_st) == tilt and int(zoom_st) == zoom:
                        break
                    else:
                        time.sleep(0.5)
            logger.info("Successfully initialize PTZ camera!")
        except:
            logger.info(traceback.format_exc())
        
    def target_set_ptz(self):
        try:
            # 현재 PTZ 상태: Pan=0, Tilt=395, Zoom=30 이 값으로 고정하여 캡쳐해야 함
            pan = self.target_pan  # azimuth (pan)
            tilt = self.target_tilt  # elevation (tilt)
            zoom = self.target_zoom   # absoluteZoom

            xml_data = f"""<PTZData>
                    <AbsoluteHigh>
                        <azimuth>{pan}</azimuth>
                        <elevation>{tilt}</elevation>
                        <absoluteZoom>{zoom}</absoluteZoom>
                    </AbsoluteHigh>
                </PTZData>"""


            # JSON 형식으로 POST 요청을 보냄
            response = requests.put(
                self.set_url,
                auth=self.auth,
                headers={'Content-Type': 'application/xml'},
                data=xml_data
            )

            # 응답 상태 코드와 내용 출력
            logger.info(f"Response Status Code: {response.status_code}")
            #print("Response Text:", response.text)
        except:
            logger.info(traceback.format_exc())

    def download_image(self):
        timestamp = time.strftime("%y%m%d-%H%M%S") + str(int(time.time() * 1000) % 1000).zfill(3)
        filename = f"img_{timestamp}"

        # 디렉토리가 없으면 생성
        dir_path = RESULT_FOLDER
        if not os.path.exists(dir_path):
            os.makedirs(dir_path)
        # 이미지 저장
        os.system(f'wget --user={self.username} --password={self.password} {self.cap_url} -O ./{dir_path}/{filename}.jpg')
        return f'{dir_path}/{filename}.jpg'


###################################################
#                   Model setting                 #
###################################################

class Model():
    def __init__(self):
        self.config = self.set_config()
        self.device = self.config["device"]
        print(f'Device: {self.device}')
        logger.info(f'Device: {self.device}')
        self.seed = self.config["seed"]
        self.num_classes = self.config["num_classes"]
        self.model_name = self.config["model_name"]
        self.model= timm.create_model(self.model_name, pretrained=True, num_classes=self.num_classes).to(self.device)
        self.ckpt_path = self.config["ckpt_path"]
        self.model.load_state_dict(torch.load(self.ckpt_path, map_location=torch.device(self.device),weights_only=True))
        self.transform = transforms.Compose([
            transforms.Resize((384, 384)),
            transforms.ToTensor()
        ])
    def set_config(self):
        with open('./configs/config_cup_detect.json', 'r') as f:
            data = json.load(f)
        return data

    def seed_everything(self):
        # 동일한 조건으로 학습 시, 동일한 결과를 얻기 위해 seed 고정
        torch.manual_seed(self.seed)
        torch.cuda.manual_seed(self.seed)
        torch.cuda.manual_seed_all(self.seed)  # if use multi-GPU
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        np.random.seed(self.seed)
        random.seed(self.seed)


    # 실시간 데이터 inference 할 때 사용
    def inference(self, img_path):
        image = Image.open(img_path)
        #cropped_img_L = image.crop((340, 0, 1350, image.height)) 
        #cropped_img_R = image.crop((1320, 0, image.width-230, image.height))
        cropped_img_L = image.crop((int(image.width*0.08), 0, int(image.width*0.45), image.height*0.8))
        cropped_img_R = image.crop((int(image.width*0.516), 0, int(image.width*0.85), image.height*0.8))
        
        cropped_img_L.save(f'{RESULT_FOLDER}/cropped_img_L.jpg')
        cropped_img_R.save(f'{RESULT_FOLDER}/cropped_img_R.jpg')


        t_image_L = self.transform(cropped_img_L).unsqueeze(0)
        t_image_R = self.transform(cropped_img_R).unsqueeze(0)
        
        with torch.no_grad():
            self.model.eval()

            inputs_L = t_image_L.to(self.device)
            outputs_L = self.model(inputs_L)

            inputs_R = t_image_R.to(self.device)
            outputs_R = self.model(inputs_R)

            preds_L = torch.argmax(outputs_L, dim=-1)
            preds_R = torch.argmax(outputs_R, dim=-1)
            
        return preds_L.detach().cpu().numpy()[0], preds_R.detach().cpu().numpy()[0]


###################################################
#              Model & cam setting                #
###################################################

# model load
model = Model()
model.seed_everything()
# 카메라 셋팅
cam = PTZ_cam()


###################################################
#                 MQTT setting                    #
###################################################
with open('./configs/config_cup_detect.json', 'r') as f:
    mqtt_info = json.load(f)

BROKER = mqtt_info["mqtt_broker"]
PORT = mqtt_info["mqtt_port"]
TOPIC_INPUT = mqtt_info["topic_input"]
TOPIC_OUTPUT = mqtt_info["topic_output"]
CA_FILE = mqtt_info["ca_file_path"]
CRT_FILE = mqtt_info["crt_file_path"]
KEY_FILE = mqtt_info["key_file_path"]


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("연결 성공! 토픽 구독 중...")
        logger.info("연결 성공! 토픽 구독 중...")

        client.subscribe(TOPIC_INPUT)
    else:
        print(f"연결 실패, 오류 코드: {rc}")
        logger.error(f"연결 실패, 오류 코드: {rc}")

def on_message(client, userdata, msg):
    global cam
    while True:
        ptz_status_ck, _, _ = cam.get_ptz_status()
        if ptz_status_ck != None:
            message = msg.payload.decode()
            print(f"Message received on topic '{msg.topic}': {message}")
            logger.info(f"Message received on topic '{msg.topic}': {message}")

            start_cam = time.time()
            # ptz 카메라 초기화
            logger.info(f"Start initialize PTZ cam!")
            cam.init_ptz()

            # 타겟 포인트로 이동
            cam.target_set_ptz()
            time.sleep(2.5)
            pan_tg, tilt_tg, zoom_tg = cam.get_ptz_status()
            logger.info(f'Move to pan: {pan_tg}, tilt: {tilt_tg}, zoom: {zoom_tg}')
            
            while True:
                pan_ck, tilt_ck, zoom_ck = cam.get_ptz_status()
                if int(pan_ck) == int(cam.target_pan) and int(tilt_ck) == int(cam.target_tilt) and int(zoom_ck) == int(cam.target_zoom):
                    img_path = cam.download_image()
                    time.sleep(1)
                    break
                else:
                    time.sleep(1)
                    logger.info('wait for setting cam')
                    pass
            break
        else:
            cam = PTZ_cam()
            logger.error('Reconnect PTZ cam')
            pass

    
    
    # inference
    start = time.time()
    result_L, result_R = model.inference(img_path)
    end = time.time()

    logger.info(f'Inference time: {end - start}')
    print(f'Inference time: {end - start}')

    result_dict = {"left": str(result_L), "right":str(result_R)}
    logger.info(f'Inference result(L / R): {result_dict}')
    print(f'Inference result(L / R): {result_dict}')
    # 저장된 이미지 삭제
    #os.remove(img_path)
    
    # mqtt pub
    client.publish(TOPIC_OUTPUT, json.dumps(result_dict))
    end = time.time()
    logger.info(f'Total time: {end - start_cam}')
    print(f'Total time: {end - start_cam}')

    cam.return_ptz()
    time.sleep(3)
    pan_re, tilt_re, zoom_re = cam.get_ptz_status()
    logger.info(f'Return to pan: {pan_re}, tilt: {tilt_re}, zoom: {zoom_re}')
    print(f'Return to pan: {pan_re}, tilt: {tilt_re}, zoom: {zoom_re}')
    logger.info("Waiting message..")
    print("Waiting message..")

if __name__ == "__main__":
    try:
        # MQTT 클라이언트 생성
        client = mqtt.Client()
        # TLS 인증서 설정
        client.tls_set(
            ca_certs=CA_FILE,
            certfile=CRT_FILE,
            keyfile=KEY_FILE,
            tls_version=ssl.PROTOCOL_TLSv1_2
        )

        client.on_connect = on_connect
        client.on_message = on_message

        # 브로커 연결
        client.connect(BROKER, PORT)
        client.loop_forever()
    except:
        print(traceback.format_exc())
        logger.info(traceback.format_exc())
        client.disconnect()
