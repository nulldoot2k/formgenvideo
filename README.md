# How to work

Kiến trúc

```
┌─────────────┐
│   Browser   │
└──────┬──────┘
       │
       ▼
┌─────────────┐      ┌─────────────┐
│   Master    │◄────►│    Redis    │
│  (Flask)    │      │   (Queue)   │
└─────────────┘      └──────┬──────┘
                            │
                    ┌───────┼───────┐
                    ▼       ▼       ▼
                ┌────┐  ┌────┐  ┌────┐
                │ W1 │  │ W2 │  │ W3 │
                └────┘  └────┘  └────┘
```

Run command
```
docker-compose up --scale worker=3 --build -d
```

Uninstall

```
docker-compose down -v
docker rmi $(docker images -a -q)
docker image rm formai_web:latest
docker image rm formai_master:latest
docker image rm formai_worker:latest
```
