import requests
import json
from shapely.geometry import Point, shape
from shapely.ops import unary_union
import time
import logging
import pyodbc
import urllib.parse

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class CoordinateValidator:
    def __init__(self, server='localhost', database=None, username=None, password=None, 
                 driver='{ODBC Driver 17 for SQL Server}', port=1433, timeout=30):
        self.server = server
        self.database = database
        self.username = username
        self.password = password
        self.driver = driver
        self.port = port
        self.timeout = timeout
        self.country_boundaries = {}
        self.cache_file = 'country_boundaries_cache.json'
        
    def get_connection(self):
        """
        Create a robust SQL Server connection with error handling
        """
        try:
            # Build connection string with timeout and retry settings
            if self.username and self.password:
                # SQL Server Authentication
                conn_str = (
                    f"DRIVER={self.driver};"
                    f"SERVER={self.server},{self.port};"
                    f"DATABASE={self.database};"
                    f"UID={self.username};"
                    f"PWD={self.password};"
                    f"Connection Timeout={self.timeout};"
                    f"Command Timeout={self.timeout};"
                    "TrustServerCertificate=yes;"
                    "Encrypt=yes;"
                )
            else:
                # Windows Authentication
                conn_str = (
                    f"DRIVER={self.driver};"
                    f"SERVER={self.server},{self.port};"
                    f"DATABASE={self.database};"
                    "Trusted_Connection=yes;"
                    f"Connection Timeout={self.timeout};"
                    f"Command Timeout={self.timeout};"
                    "TrustServerCertificate=yes;"
                )
            
            connection = pyodbc.connect(conn_str)
            connection.timeout = self.timeout
            return connection
            
        except pyodbc.Error as e:
            logger.error(f"SQL Server connection error: {e}")
            raise
    
    def get_connection(self):
        """
        Create a robust SQL Server connection with retry logic for handling connection drops
        """
        max_retries = 3
        retry_delay = 2
        
        for attempt in range(max_retries):
            try:
                if self.username and self.password:
                    # SQL Server Authentication
                    conn_str = (
                        f"DRIVER={self.driver};"
                        f"SERVER={self.server},{self.port};"
                        f"DATABASE={self.database};"
                        f"UID={self.username};"
                        f"PWD={self.password};"
                        f"Connection Timeout={self.timeout};"
                        f"Command Timeout={self.timeout};"
                        "TrustServerCertificate=yes;"
                        "Encrypt=Optional;"
                        "MultipleActiveResultSets=True;"
                        "ApplicationIntent=ReadOnly;"
                    )
                else:
                    # Windows Authentication
                    conn_str = (
                        f"DRIVER={self.driver};"
                        f"SERVER={self.server},{self.port};"
                        f"DATABASE={self.database};"
                        "Trusted_Connection=yes;"
                        f"Connection Timeout={self.timeout};"
                        f"Command Timeout={self.timeout};"
                        "TrustServerCertificate=yes;"
                        "MultipleActiveResultSets=True;"
                        "ApplicationIntent=ReadOnly;"
                    )
                
                connection = pyodbc.connect(conn_str, autocommit=True)
                logger.info(f"SQL Server connection successful on attempt {attempt + 1}")
                return connection
                
            except pyodbc.Error as e:
                logger.warning(f"Connection attempt {attempt + 1} failed: {e}")
                if attempt < max_retries - 1:
                    logger.info(f"Retrying in {retry_delay} seconds...")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    logger.error("All connection attempts failed")
                    raise
    
    def get_site_coordinates(self):
        """
        Retrieve site coordinates with their country information from the database
        """
        query = """        """
        
        connection = None
        try:
            connection = self.get_connection()
            cursor = connection.cursor()
            cursor.execute(query)
            results = cursor.fetchall()
            logger.info(f"Retrieved {len(results)} sites with coordinates")
            return results
            
        except pyodbc.Error as e:
            logger.error(f"Database query error: {e}")
            return []
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            return []
        finally:
            if connection:
                try:
                    connection.close()
                except:
                    pass
    
    def load_cached_boundaries(self):
        """Load country boundaries from cache file if exists"""
        try:
            with open(self.cache_file, 'r') as f:
                self.country_boundaries = json.load(f)
                logger.info(f"Loaded {len(self.country_boundaries)} countries from cache")
                return True
        except FileNotFoundError:
            logger.info("No cache file found, will fetch boundaries from API")
            return False
        except json.JSONDecodeError:
            logger.warning("Cache file corrupted, will refetch boundaries")
            return False
    
    def save_boundaries_cache(self):
        """Save country boundaries to cache file"""
        try:
            with open(self.cache_file, 'w') as f:
                json.dump(self.country_boundaries, f)
                logger.info("Saved country boundaries to cache")
        except Exception as e:
            logger.error(f"Failed to save cache: {e}")
    
    def get_country_boundary(self, country_name):
        """
        Get country boundary using multiple fallback methods
        """
        if country_name in self.country_boundaries:
            return self.country_boundaries[country_name]
        
        # Method 1: Try Nominatim with proper headers and rate limiting
        try:
            url = "https://nominatim.openstreetmap.org/search"
            headers = {
                'User-Agent': 'CoordinateValidator/1.0 (coordinate-validation-script)',
                'Accept': 'application/json',
                'Accept-Language': 'en'
            }
            params = {
                'q': f"{country_name}",
                'format': 'geojson',
                'polygon_geojson': 1,
                'limit': 1,
                'addressdetails': 1,
                'extratags': 1,
                'namedetails': 1
            }
            
            # Add delay to respect rate limits
            time.sleep(1.5)
            
            response = requests.get(url, params=params, headers=headers, timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('features') and len(data['features']) > 0:
                    geometry = data['features'][0]['geometry']
                    self.country_boundaries[country_name] = geometry
                    logger.info(f"Fetched boundary for {country_name} via Nominatim")
                    return geometry
            else:
                logger.warning(f"Nominatim returned status {response.status_code} for {country_name}")
                
        except Exception as e:
            logger.warning(f"Nominatim failed for {country_name}: {e}")
        
        # Method 2: Try REST Countries API + Nominatim for ISO code
        try:
            # Get country ISO code first
            countries_url = "https://restcountries.com/v3.1/name/" + country_name.replace(' ', '%20')
            response = requests.get(countries_url, timeout=10)
            
            if response.status_code == 200:
                countries_data = response.json()
                if countries_data and len(countries_data) > 0:
                    iso_code = countries_data[0].get('cca2', '').lower()
                    
                    if iso_code:
                        # Try with ISO code
                        time.sleep(1.5)
                        iso_url = "https://nominatim.openstreetmap.org/search"
                        iso_params = {
                            'country': iso_code,
                            'format': 'geojson',
                            'polygon_geojson': 1,
                            'limit': 1
                        }
                        
                        iso_response = requests.get(iso_url, params=iso_params, headers=headers, timeout=30)
                        if iso_response.status_code == 200:
                            iso_data = iso_response.json()
                            if iso_data.get('features') and len(iso_data['features']) > 0:
                                geometry = iso_data['features'][0]['geometry']
                                self.country_boundaries[country_name] = geometry
                                logger.info(f"Fetched boundary for {country_name} via ISO code")
                                return geometry
                                
        except Exception as e:
            logger.warning(f"REST Countries + ISO method failed for {country_name}: {e}")
        
        # Method 3: Try Natural Earth Data (simplified approach)
        try:
            # Use a simplified bounding box approach as fallback
            bbox_url = "https://nominatim.openstreetmap.org/search"
            bbox_params = {
                'q': f"{country_name}",
                'format': 'json',
                'limit': 1,
                'addressdetails': 1
            }
            
            time.sleep(1.5)
            bbox_response = requests.get(bbox_url, params=bbox_params, headers=headers, timeout=30)
            
            if bbox_response.status_code == 200:
                bbox_data = bbox_response.json()
                if bbox_data and len(bbox_data) > 0:
                    result = bbox_data[0]
                    if all(key in result for key in ['boundingbox']):
                        # Create a simple bounding box geometry
                        bbox = result['boundingbox']
                        min_lat, max_lat, min_lon, max_lon = map(float, bbox)
                        
                        # Create a simple rectangular polygon from bounding box
                        bbox_geometry = {
                            "type": "Polygon",
                            "coordinates": [[
                                [min_lon, min_lat],
                                [max_lon, min_lat], 
                                [max_lon, max_lat],
                                [min_lon, max_lat],
                                [min_lon, min_lat]
                            ]]
                        }
                        
                        self.country_boundaries[country_name] = bbox_geometry
                        logger.info(f"Using bounding box for {country_name} (less accurate)")
                        return bbox_geometry
                        
        except Exception as e:
            logger.warning(f"Bounding box method failed for {country_name}: {e}")
        
        logger.error(f"All methods failed for {country_name}")
        return None
    
    def point_in_country(self, lat, lng, country_name):
        """
        Check if a point (lat, lng) is within the country boundary
        """
        try:
            lat_float = float(lat)
            lng_float = float(lng)
            point = Point(lng_float, lat_float)  # Note: Point takes (x, y) = (lng, lat)
            
            boundary_geom = self.get_country_boundary(country_name)
            if not boundary_geom:
                return None, "No boundary data available"
            
            # Convert GeoJSON to Shapely geometry
            country_shape = shape(boundary_geom)
            
            # Handle MultiPolygon geometries
            if hasattr(country_shape, 'geoms'):
                # MultiPolygon - check if point is in any of the polygons
                for geom in country_shape.geoms:
                    if geom.contains(point):
                        return True, "Point is within country boundary"
            else:
                # Single Polygon
                if country_shape.contains(point):
                    return True, "Point is within country boundary"
            
            return False, "Point is outside country boundary"
            
        except ValueError as e:
            return None, f"Invalid coordinates: {e}"
        except Exception as e:
            return None, f"Error checking point: {e}"
    
    def validate_all_sites(self):
        """
        Validate all sites and return results
        """
        # Load cached boundaries if available
        self.load_cached_boundaries()
        
        sites = self.get_site_coordinates()
        results = []
        
        logger.info(f"Validating {len(sites)} sites")
        
        for site in sites:
            site_id, site_name, city_name, country_name, country_id, lat, lng = site
            
            is_valid, message = self.point_in_country(lat, lng, country_name)
            
            result = {
                'site_id': site_id,
                'site_name': site_name,
                'city_name': city_name,
                'country_name': country_name,
                'latitude': lat,
                'longitude': lng,
                'is_valid': is_valid,
                'message': message
            }
            
            results.append(result)
            
            # Log invalid coordinates
            if is_valid is False:
                logger.warning(f"Site {site_name} (ID: {site_id}) coordinates ({lat}, {lng}) "
                             f"are outside {country_name}")
            elif is_valid is None:
                logger.error(f"Could not validate Site {site_name} (ID: {site_id}): {message}")
        
        # Save boundaries to cache
        self.save_boundaries_cache()
        
        return results
    
    def generate_report(self, results):
        """
        Generate a summary report of validation results
        """
        total_sites = len(results)
        valid_sites = sum(1 for r in results if r['is_valid'] is True)
        invalid_sites = sum(1 for r in results if r['is_valid'] is False)
        error_sites = sum(1 for r in results if r['is_valid'] is None)
        
        print("\n" + "="*60)
        print("COORDINATE VALIDATION REPORT")
        print("="*60)
        print(f"Total Sites Validated: {total_sites}")
        print(f"Valid Coordinates: {valid_sites}")
        print(f"Invalid Coordinates: {invalid_sites}")
        print(f"Validation Errors: {error_sites}")
        print(f"Success Rate: {(valid_sites/total_sites)*100:.1f}%")
        
        if invalid_sites > 0:
            print("\nSITES WITH INVALID COORDINATES:")
            print("-" * 40)
            for result in results:
                if result['is_valid'] is False:
                    print(f"Site: {result['site_name']} (ID: {result['site_id']})")
                    print(f"  City: {result['city_name']}")
                    print(f"  Country: {result['country_name']}")
                    print(f"  Coordinates: ({result['latitude']}, {result['longitude']})")
                    print(f"  Issue: {result['message']}")
                    print()
        
        if error_sites > 0:
            print("\nSITES WITH VALIDATION ERRORS:")
            print("-" * 40)
            for result in results:
                if result['is_valid'] is None:
                    print(f"Site: {result['site_name']} (ID: {result['site_id']})")
                    print(f"  Error: {result['message']}")
                    print()

def main():
    # SQL Server Configuration
    DB_CONFIG = {
        'server': '',              # or your server name/IP
        'database': '',     # Update with your database name
        'username': None,        # Update with your username (or None for Windows Auth)
        'password': None,        # Update with your password (or None for Windows Auth)
        'driver': '{ODBC Driver 17 for SQL Server}',  # or '{SQL Server}' for older versions
        'port': 1433,                       # Default SQL Server port
        'timeout': 30                       # Connection timeout in seconds
    }
    
    # Create validator instance
    validator = CoordinateValidator(**DB_CONFIG)
    
    try:
        # Test connection first
        logger.info("Testing database connection...")
        test_conn = validator.get_connection()
        test_conn.close()
        logger.info("Database connection test successful")
        
        # Run validation
        results = validator.validate_all_sites()
        
        # Generate report
        validator.generate_report(results)
        
        # Optionally save results to CSV
        import csv
        with open('coordinate_validation_results.csv', 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['site_id', 'site_name', 'city_name', 'country_name', 
                         'latitude', 'longitude', 'is_valid', 'message']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(results)
        
        logger.info("Results saved to coordinate_validation_results.csv")
        
    except pyodbc.Error as e:
        logger.error(f"SQL Server error: {e}")
        logger.error("Common solutions:")
        logger.error("1. Check if SQL Server is running")
        logger.error("2. Verify server name and port")
        logger.error("3. Check credentials")
        logger.error("4. Ensure ODBC driver is installed")
        logger.error("5. Check firewall settings")
    except Exception as e:
        logger.error(f"Validation failed: {e}")

if __name__ == "__main__":
    main()