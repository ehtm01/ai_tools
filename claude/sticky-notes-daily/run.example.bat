@echo off
REM 작업 스케줄러용 래퍼. 이 .bat 과 같은 폴더의 daily_sticky.py 를 실행한다.
REM pyw = Python 런처(windowless). 콘솔 창이 뜨지 않는다.
REM pyw 가 없으면 pythonw 또는 python 으로 바꿔서 사용.
REM 이 파일을 run.bat 으로 복사해서 쓰세요.

pyw "%~dp0daily_sticky.py"
