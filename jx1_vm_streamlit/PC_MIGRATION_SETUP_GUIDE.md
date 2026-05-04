# Huong dan cai dat va chuyen PC cho JX1 VM Streamlit

Tai lieu nay dung de mang bo server/tool sang mot PC Windows khac va dung lai dung quy trinh hien tai: Windows host chay PaySys/RelayServer/Streamlit/client, CentOS 7 VM chay server Linux va DB.

## 1. Kien truc can nam

Mo hinh dang dung:

- Windows host: chay tool Streamlit, PaySys Windows, RelayServer Windows, client game va cac tool phu tro.
- CentOS 7 VM: IP co dinh `192.168.1.100`, user SSH `root`, game path `/home/jxser`.
- Streamlit dieu khien VM bang OpenSSH `ssh/scp`, khong dung PuTTY.
- Server start tuan tu: `DB preflight -> PaySys -> RelayServer -> cleanup -> goddess_y -> bishop_y -> s3relay_y -> jx_linux_y`.
- Account tool moi nam trong Streamlit, tao tai khoan truc tiep qua MSSQL container tren VM, khong phu thuoc GJXTool cu.

Khong nen tron lan giua source tham khao `gateway/simcity-*` va server dang chay. Server dang chay tren VM la `/home/jxser`.

## 2. Thu muc bat buoc can copy sang PC moi

Khuyen nghi copy nguyen thu muc:

```text
F:\Jx1_2026_LOC
```

Toi thieu can co cac phan sau:

```text
F:\Jx1_2026_LOC\apps\jx1_vm_streamlit
F:\Jx1_2026_LOC\serversetup\paysyswin
F:\Jx1_2026_LOC\Client_VLTK_Offline-003          (hoac client dang dung)
F:\Jx1_2026_LOC\server1                         (ban local de tham khao/backup)
F:\Jx1_2026_LOC\gateway                         (ban local de tham khao/backup)
F:\Jx1_2026_LOC\Game Server                     (neu van can tool cu/phu tro)
```

Neu duong dan khac `F:\Jx1_2026_LOC`, can vao Streamlit sua lai path PaySys/RelayServer trong Runtime configuration roi bam `Save Runtime Config`.

## 3. Yeu cau tren Windows host

### 3.1. He dieu hanh

- Windows 10/11 64-bit.
- Nen dat o dia co duong dan ngan, vi nhieu tool JX cu rat nhay voi duong dan co dau/cach.
- Khuyen nghi giu dung `F:\Jx1_2026_LOC` de giam loi cau hinh.

### 3.2. Python

Cai Python 3.11 hoac 3.12 va tick `Add Python to PATH`.

Kiem tra:

```powershell
python --version
py -3 --version
```

Neu dung winget:

```powershell
winget install Python.Python.3.12
```

### 3.3. OpenSSH Client

Tool can `ssh.exe` va `scp.exe` trong PATH.

Kiem tra:

```powershell
ssh -V
scp
```

Neu chua co:

- Windows Settings -> Optional Features -> Add a feature -> OpenSSH Client.
- Hoac PowerShell Admin:

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0
```

### 3.4. Firewall/antivirus

Cho phep cac tien trinh sau qua Windows Firewall/Antivirus:

```text
F:\Jx1_2026_LOC\serversetup\paysyswin\Sword3PaySys.exe
F:\Jx1_2026_LOC\serversetup\paysyswin\S3RelayServer.exe
python.exe / pythonw.exe cua .venv Streamlit
```

Neu firewall chan, PaySys/RelayServer co the khong bat duoc port hoac client khong dang nhap duoc.

### 3.5. SQL tools

Khong bat buoc cai local `sqlcmd`, vi tool hien tai co the tao account qua Docker MSSQL container `jx1_mssql` tren VM.

Neu cai SQL Native Client/SQLCMD cu va bi loi handshake, khong nen dung GJXTool cu. Dung tab `Tao tai khoan` trong Streamlit.

## 4. Yeu cau tren CentOS 7 VM

### 4.1. Cach tot nhat

Nen export/clone nguyen VM dang chay tot. Cach nay giu lai:

- `/home/jxser`
- MySQL game DB
- Docker MSSQL container `jx1_mssql`
- quyen executable cua cac binary Linux
- cac file cau hinh server da fix

### 4.2. Network

VM phai dat IP co dinh:

```text
192.168.1.100
```

Tu Windows host kiem tra:

```powershell
ping 192.168.1.100
ssh root@192.168.1.100
```

Thong tin mac dinh:

```text
Host: 192.168.1.100
User: root
Password: 123456
Game path: /home/jxser
```

Neu doi IP/password, can sua trong Streamlit Runtime configuration va bam `Save Runtime Config`.

### 4.3. SSH

Tren CentOS 7:

```bash
systemctl enable sshd
systemctl start sshd
systemctl status sshd
```

Neu firewall CentOS bat:

```bash
firewall-cmd --permanent --add-service=ssh
firewall-cmd --reload
```

### 4.4. Cau truc `/home/jxser`

Can co cac thu muc/chay duoc:

```text
/home/jxser/gateway
/home/jxser/gateway/s3relay
/home/jxser/server1
/home/jxser/start_logs
```

Binary chinh:

```text
/home/jxser/gateway/goddess_y
/home/jxser/gateway/bishop_y
/home/jxser/gateway/s3relay/s3relay_y
/home/jxser/server1/jx_linux_y
```

Kiem tra quyen chay:

```bash
cd /home/jxser
ls -l gateway/goddess_y gateway/bishop_y gateway/s3relay/s3relay_y server1/jx_linux_y
chmod +x gateway/goddess_y gateway/bishop_y gateway/s3relay/s3relay_y server1/jx_linux_y
```

### 4.5. Docker/MSSQL container

Account DB hien dang di qua container MSSQL tren VM, ten container:

```text
jx1_mssql
```

Kiem tra:

```bash
docker ps
ss -lntp | grep 1433
```

Thong tin DB mac dinh:

```text
MSSQL host: 192.168.1.100
MSSQL port: 1433
Database: account_tong
User: sa
Password: SAJx123456
```

Bang can co:

```text
Account_Info
Account_Habitus
```

Neu container khong chay, PaySys/bishop se bao `Connect DB Error` hoac `bishop_y not ready`.

### 4.6. MySQL game DB

Tool preflight dang check MySQL port:

```text
MySQL host: 192.168.1.100
MySQL port: 3306
```

Kiem tra tren VM:

```bash
ss -lntp | grep 3306
```

## 5. Cai va chay Streamlit tool

Tren Windows host, chay:

```text
F:\Jx1_2026_LOC\apps\jx1_vm_streamlit\run_app.bat
```

Lan dau tool se:

- tao `.venv`
- cai `streamlit>=1.36.0`
- mo app Streamlit tren browser, thuong la `http://localhost:8501`

Neu muon chay thu cong:

```powershell
cd F:\Jx1_2026_LOC\apps\jx1_vm_streamlit
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## 6. Cau hinh Runtime trong Streamlit

Vao sidebar `Runtime configuration`, dien/ktra:

```text
Host: 192.168.1.100
User: root
Password: 123456
GamePath: /home/jxser
PaySys exe: F:\Jx1_2026_LOC\serversetup\paysyswin\Sword3PaySys.exe
RelayServer exe: F:\Jx1_2026_LOC\serversetup\paysyswin\S3RelayServer.exe
MySQL host/port: 192.168.1.100 / 3306
MSSQL host/port: 192.168.1.100 / 1433
MSSQL DB: account_tong
MSSQL user: sa
MSSQL password: SAJx123456
```

Sau khi dien xong bam:

```text
Save Runtime Config
```

Luu y: file `runtime_config.json` co luu password dang plain text. Chi copy file nay sang PC khac neu chap nhan mang theo credential.

## 7. Quy trinh start/stop dung

### 7.1. AutoStart dung chuan

Thu tu bat buoc:

```text
DB preflight
-> PaySys
-> RelayServer
-> cleanup process cu tren CentOS
-> goddess_y
-> bishop_y
-> s3relay_y
-> jx_linux_y
```

Ly do:

- PaySys can ket noi MSSQL truoc.
- RelayServer can co sau PaySys.
- `bishop_y` phu thuoc DB/PaySys, start sai thu tu rat de `Connect DB Error` hoac crash.
- `jx_linux_y` chi nen start sau khi gateway da san sang.

Trong Streamlit dung tab:

```text
Service Control -> AutoStart
```

### 7.2. AutoOff

Dung khi muon tat stack:

```text
Service Control -> AutoOff
```

Quy trinh stop:

```text
stop s3relay_y
stop jx_linux_y
stop bishop_y
stop goddess_y
kill RelayServer Windows
kill PaySys Windows
```

AutoOff mac dinh khong poweroff CentOS VM.

### 7.3. Reload

Dung khi chi reload phan GameServer:

```text
Service Control -> Reload
```

Reload chi dung cho:

```text
s3relay_y
jx_linux_y
```

Khong dung reload thay cho full restart khi PaySys/RelayServer/bishop loi DB.

## 8. Client game

Copy client sang PC moi, vi du:

```text
F:\Jx1_2026_LOC\Client_VLTK_Offline-003
```

Can dam bao client tro ve IP server dung:

```text
192.168.1.100
```

Tuy ban client, IP co the nam trong launcher/config/serverlist. Sau khi AutoStart thanh cong, moi mo client login.

## 9. Tao tai khoan

Dung khu vuc `Tao tai khoan / thay the GJXTool cu` trong Streamlit.

Khuyen nghi:

- Username chi dung chu, so, dau gach duoi `_`.
- Do dai username <= 12 ky tu.
- Khong dung GJXTool cu neu gap loi `[SQL Server Native Client 10.0] unable to establish connection`.

Tool moi ghi truc tiep vao MSSQL `account_tong` qua container `jx1_mssql`.

## 10. Checklist sau khi chuyen sang PC moi

Lam tu tren xuong duoi:

1. Copy/restore `F:\Jx1_2026_LOC`.
2. Import/clone CentOS 7 VM.
3. Dat IP VM thanh `192.168.1.100`.
4. Tu Windows `ping 192.168.1.100` thanh cong.
5. Tu Windows `ssh root@192.168.1.100` thanh cong.
6. Kiem tra tren VM co `/home/jxser`.
7. Kiem tra Docker/MSSQL container `jx1_mssql` dang chay.
8. Chay `run_app.bat`.
9. Vao Runtime configuration, dien config va `Save Runtime Config`.
10. Tab `Health / Logs` -> bam `DB Check`.
11. Tab `Health / Logs` -> bam `Status`.
12. Tab `Service Control` -> bam `AutoStart`.
13. Sau khi AutoStart xong, bam `Check Logs`.
14. Tao tai khoan bang Streamlit Account Tool.
15. Mo client, login, tao/vao nhan vat.

## 11. Loi thuong gap va cach xu ly

### 11.1. `ssh` hoac `scp` not found

Nguyen nhan: Windows chua cai OpenSSH Client.

Xu ly: cai OpenSSH Client va mo terminal moi.

### 11.2. `DB Check failed`, MSSQL timeout port 1433

Nguyen nhan co the:

- VM khong dung IP `192.168.1.100`.
- Docker/MSSQL container `jx1_mssql` chua chay.
- Firewall chan port 1433.
- Sai password MSSQL.

Kiem tra tren VM:

```bash
docker ps
ss -lntp | grep 1433
```

### 11.3. PaySys hien `Connect DB Error`

Nguyen nhan chinh la PaySys khong ket noi duoc MSSQL account DB.

Can kiem tra:

```text
MSSQL host: 192.168.1.100
MSSQL port: 1433
Database: account_tong
User: sa
Password: SAJx123456
```

Sau khi fix DB, AutoOff roi AutoStart lai dung thu tu.

### 11.4. `bishop_y not ready` hoac segmentation fault

Thuong la loi phu thuoc DB/PaySys/RelayServer hoac start sai thu tu.

Lam lai:

1. AutoOff.
2. DB Check.
3. AutoStart.
4. Doc Runtime Output va start log `/home/jxser/start_logs/bishop_y_*.out`.

### 11.5. Start stack failed exit code 1

Xem ngay tab `Runtime -> Output`. Tool da in buoc nao dang loi.

Thuong gap:

- DB preflight fail.
- PaySys/RelayServer path sai.
- SSH vao VM fail.
- Binary Linux khong co quyen execute.
- Process cu con treo.

### 11.6. Doi o dia hoac duong dan Windows

Neu khong dung `F:\Jx1_2026_LOC`, can sua:

```text
PaySys exe
RelayServer exe
Client path neu co
```

Trong Streamlit sua xong bam `Save Runtime Config`.

### 11.7. GJXTool cu khong tao duoc account

Khong uu tien sua GJXTool cu. Dung account tool trong Streamlit vi no tranh loi SQL Native Client cu.

## 12. Backup va an toan khi sua server

Truoc khi sua file server tren VM:

- Backup file goc co timestamp.
- Khong ghi de hang loat `/home/jxser` neu chua co backup.
- Neu upload file bang Streamlit File transfer, chi upload dung file can thay.
- Sau khi sua Lua, can dam bao dung cu phap Lua4/ANSI neu file game yeu cau.

Quy uoc backup nen dung:

```text
filename.lua.bak_YYYYMMDD_HHMMSS
```

## 13. Dong goi tool de mang sang PC khac

Tai thu muc:

```text
F:\Jx1_2026_LOC\apps\jx1_vm_streamlit
```

Chay:

```text
package.bat
```

File zip tao ra:

```text
F:\Jx1_2026_LOC\apps\jx1_vm_streamlit.zip
```

Zip nay gom app/tool/config co ban. Tuy nhien zip tool khong thay the cho toan bo game server/client. Khi chuyen PC that su van nen copy ca `F:\Jx1_2026_LOC` va VM.

## 14. Thu tu cai moi tren PC khac - ban ngan gon

1. Cai Python 3.11/3.12.
2. Cai OpenSSH Client.
3. Copy `F:\Jx1_2026_LOC` sang PC moi.
4. Import/clone CentOS 7 VM, dat IP `192.168.1.100`.
5. Dam bao SSH `root/123456` vao VM duoc.
6. Dam bao `/home/jxser` va DB containers tren VM chay duoc.
7. Chay `F:\Jx1_2026_LOC\apps\jx1_vm_streamlit\run_app.bat`.
8. Save Runtime Config trong Streamlit.
9. Bam `DB Check`.
10. Bam `AutoStart`.
11. Tao account bang Streamlit.
12. Mo client va test login/map.

## 15. Nguyen tac van hanh

- Khong start process song song lung tung. Stack nay phai start tuan tu.
- Khi loi, doc Runtime Output truoc, khong restart lien tuc khi chua ro buoc fail.
- Khi sua server, backup truoc khi ghi de.
- Khong lay source tham khao `gateway/simcity-*` ghi de truc tiep len server dang chay neu chua so sanh.
- GJXTool cu chi de tham khao; account tool moi trong Streamlit la duong chinh.
