python3 -m venv venv
sleep 5
source /home/sdt/worksapce/mlmv/cup_detection/venv/bin/activate
sleep 1
pip install -r requirements.txt
mkdir /home/sdt/worksapce/mlmv/cup_detection/weights
cd /home/sdt/worksapce/mlmv/cup_detection/weights
gdown https://drive.google.com/uc?id=1OEpvSaMMxxYLdzvafa6Cu2RBCh6-7PRl
sudo cp /home/sdt/worksapce/mlmv/cup_detection/cup_detection.service /etc/systemd/system/
sudo systemctl enable cup_detection.service
sudo systemctl start cup_detection.service

