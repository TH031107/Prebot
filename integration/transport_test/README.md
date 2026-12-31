# 주문 API 전송 시험

`jetson_order_check.py`는 Python 3.8 이상 표준 라이브러리로 동작하는 수동 전송 시험 클라이언트다. 실제 모델 추론·로봇 제어를 하지 않는다.

단위 검사는 네트워크 대신 모의 전송을 사용한다.

```bash
cd integration/transport_test
python -m unittest test_jetson_order_check -v
```

실제 claim·event 명령은 백엔드 상태를 바꾸므로, 접속 대상·시험 주문·기존 미완료 실행을 확인한 뒤 사용한다. 인증 값과 SQLite 상태 파일은 Git에 넣지 않는다. 실물 동작을 하지 않은 시험을 실제 로봇 completed로 해석하지 않는다.
