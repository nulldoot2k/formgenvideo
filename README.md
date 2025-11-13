# How to work

Run command
```
docker-compose up --scale worker=3 --build -d
```

Uninstall

```
docker-compose down -v
docker rmi $(docker images -a -q)
```
