python -m venv venv
source /home/sdt/worksapce/mlmv/cup_detection/venv/bin/activate
pip install -r requirements.txt
sudo cp ./cup_detection.service /etc/systemd/system/
sudo systemctl enable cup_detection.service
sudo systemctl start cup_detection.service
