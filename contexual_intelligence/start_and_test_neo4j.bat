@echo off
echo ======================================================================
echo NEO4J CONNECTION FIX AND TEST
echo ======================================================================
echo.

cd ..\qlaws-graph
echo [1/4] Stopping Neo4j...
call docker-compose down
echo.

echo [2/4] Removing old container...
docker rm -f legal_graph_db 2>nul
echo.

echo [3/4] Starting Neo4j container...
call docker-compose up -d
echo.

echo [4/4] Waiting for Neo4j to initialize (30 seconds)...
timeout /t 30 /nobreak >nul
echo.

cd ..\contexual_intelligence
echo Testing connection...
venv\Scripts\python.exe test_neo4j_connection.py
echo.

echo ======================================================================
echo DIAGNOSTIC COMPLETE
echo ======================================================================
pause
