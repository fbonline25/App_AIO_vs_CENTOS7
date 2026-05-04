# JX1 VM Streamlit UI

Streamlit UI for controlling/debugging the JX1 VM at `192.168.1.100` and creating `account_tong` accounts without the legacy GJXTool driver.

## Run

Open this file on Windows:

```bat
F:\Jx1_2026_LOC\apps\jx1_vm_streamlit\run_app.bat
```

Default connection:

- Host: `192.168.1.100`
- User: `root`
- VM password: `123456`
- GamePath: `/home/jxser`
- MSSQL host: `192.168.1.100`
- MSSQL port: `1433`
- MSSQL database: `account_tong`
- MSSQL user: `sa`
- MSSQL password: `SAJx123456`

## Server Formula

- `DB Check`: verify MySQL game DB and MSSQL account/card DB TCP ports. If local `sqlcmd` fails because it is old, the tool checks MSSQL through the VM container `jx1_mssql`.
- `AutoStart`: DB preflight -> PaySys -> RelayServer -> cleanup -> goddess_y -> bishop_y -> s3relay_y -> jx_linux_y.
- `AutoOff`: stop s3relay_y, jx_linux_y, bishop_y, goddess_y, then kill local RelayServer and PaySys.
- `Reload`: stop/start only s3relay_y and jx_linux_y.

## Create Account

Use the expanded section `Tạo tài khoản / thay thế GJXTool cũ`:

1. Enter `Tên tài khoản` with 12 characters or less.
2. Enter `Mật khẩu cấp 1`.
3. Enter `Mật khẩu cấp 2`.
4. Click `Tạo tài khoản`.

Implementation detail:

- `Mật khẩu cấp 1` is saved to `Account_Info.cPassWord` as uppercase MD5.
- `Mật khẩu cấp 2` is saved to `Account_Info.cSecPassWord` as uppercase MD5.
- The tool inserts `Account_Info` and `Account_Habitus` in `account_tong` using `docker exec jx1_mssql sqlcmd` on the VM.

## Legacy GJXTool Note

`F:\Jx1_2026_LOC\Game Server\GJxtool\GJxtool.exe` is kept only for reference. It uses `SQL Server Native Client 10.0`, which can fail against the current MSSQL 2019 container with:

```text
[SQL Server Native Client 10.0][TCP Provider: An existing connection was forcibly closed by the remote host.]
```

Do not use the legacy exe for account creation on this setup. Use Streamlit instead.

## Logs

Local action/error logs are written under:

```text
F:\Jx1_2026_LOC\apps\jx1_vm_streamlit\logs
```
