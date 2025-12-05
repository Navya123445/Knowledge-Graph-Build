#Manually remove the conflicting network

docker network rm qlaws-graph_default


#Start the container
#Go to the root directory - qlaws-graph

#start the container
docker-compose up -d --force-recreate --remove-orphans

#Start the qlaws-graph
python -m uvicorn app.main:app --reload --port 8001

# for API swagger
http://localhost:8001/docs