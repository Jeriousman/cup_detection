python -m venv venv
source /home/sdt/worksapce/mlmv/cup_detection/venv/bin/activate
pip install -r requirements.txt
mkdir /home/sdt/worksapce/mlmv/cup_detection/weights
cd /home/sdt/worksapce/mlmv/cup_detection/weights
wget --no-check-certificate 'https://docs.google.com/uc?export=download&id='1OEpvSaMMxxYLdzvafa6Cu2RBCh6-7PRl -O vit_base_patch32_384_epochs40_250205-173851127.pth
sudo cp ./cup_detection.service /etc/systemd/system/
sudo systemctl enable cup_detection.service
sudo systemctl start cup_detection.service
