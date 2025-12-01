"""Simple Lambda function for testing autodeploy."""

import json


def handler(event, context):
    """Lambda handler function."""
    # Get HTTP method and path from Lambda Function URL event
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    
    # Simple routing
    if path == "/" or path == "":
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({
                "message": "Hello from Lambda!",
                "status": "healthy",
                "deployed_by": "autodeploy"
            })
        }
    elif path == "/health":
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"status": "ok"})
        }
    else:
        return {
            "statusCode": 404,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Not found"})
        }


# For local testing
if __name__ == "__main__":
    test_event = {"rawPath": "/", "requestContext": {"http": {"method": "GET"}}}
    result = handler(test_event, None)
    print(result)
