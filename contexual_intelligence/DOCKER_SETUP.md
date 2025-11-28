# Docker Setup for QLaws-Graph Integration

## Issue: Docker Desktop Not Running

The error you're seeing:
```
unable to get image 'neo4j:5.12.0': error during connect: Get "http://%2F%2F.%2Fpipe%2FdockerDesktopLinuxEngine/v1.51/images/neo4j:5.12.0/json": open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.
```

This means **Docker Desktop is not running** on your system.

## Solution

### Option 1: Start Docker Desktop (Recommended)

1. **Start Docker Desktop:**
   - Press `Windows Key` and search for "Docker Desktop"
   - Click to launch Docker Desktop
   - Wait for it to fully start (you'll see a Docker icon in the system tray)
   - The icon should show "Docker Desktop is running" when ready

2. **Verify Docker is running:**
   ```powershell
   docker ps
   ```
   This should show running containers (or an empty list, which is fine).

3. **Start Neo4j:**
   ```powershell
   cd C:\Users\Admin\Desktop\qlaws-graph
   docker-compose up -d
   ```

4. **Verify Neo4j is running:**
   ```powershell
   docker ps
   ```
   You should see a container named `legal_graph_db` running.

5. **Test the connection:**
   ```powershell
   cd C:\Users\Admin\Desktop\contexual_intelligence
   python -c "from services.ontology import Neo4jClient; client = Neo4jClient(); print('Connected!' if client.test_connection() else 'Failed')"
   ```

### Option 2: Use Existing Neo4j Instance

If you already have Neo4j running elsewhere, update your `.env` file:

```env
NEO4J_URI=bolt://your-neo4j-host:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-password
```

### Option 3: Install Neo4j Locally (Without Docker)

1. Download Neo4j Desktop or Community Edition from: https://neo4j.com/download/
2. Install and start Neo4j
3. Update `.env` with connection details

## Testing Without Docker

The integration code has been tested and **all components work correctly**:

✅ All imports successful  
✅ Configuration loaded  
✅ Neo4jClient with qlaws-graph methods  
✅ QLawsGraphAdapter working  
✅ Ontology schema updated  
✅ Graph builder term extraction  
✅ Connection logic implemented  

You can test the code structure without Docker. To test the actual Neo4j connection, you need Docker Desktop running.

## Quick Test Commands

Once Docker Desktop is running:

```powershell
# Start Neo4j
cd C:\Users\Admin\Desktop\qlaws-graph
docker-compose up -d

# Test connection
cd C:\Users\Admin\Desktop\contexual_intelligence
python test_qlaws_integration.py

# Test actual Neo4j connection
python -c "from services.ontology import Neo4jClient; Neo4jClient().test_connection()"
```

## Access Neo4j Browser

Once Neo4j is running, you can access the web interface at:
- **URL:** http://localhost:7474
- **Username:** neo4j
- **Password:** legaltech123

## Troubleshooting

### Docker Desktop won't start
- Check if virtualization is enabled in BIOS
- Ensure WSL2 is installed (for Windows)
- Restart your computer

### Port already in use
If port 7687 or 7474 is already in use:
```powershell
# Check what's using the port
netstat -ano | findstr :7687
netstat -ano | findstr :7474

# Or modify docker-compose.yml to use different ports
```

### Container won't start
```powershell
# Check logs
docker-compose logs neo4j

# Remove and recreate
docker-compose down
docker-compose up -d --force-recreate
```

