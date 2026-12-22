# HeartbeatPingResponse

Response to GET|POST /ping/{token} — kept tiny so it's safe to log.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**name** | **str** |  | 
**status** | **str** |  | [optional] [default to 'ok']

## Example

```python
from pulsegrid_sdk.models.heartbeat_ping_response import HeartbeatPingResponse

# TODO update the JSON string below
json = "{}"
# create an instance of HeartbeatPingResponse from a JSON string
heartbeat_ping_response_instance = HeartbeatPingResponse.from_json(json)
# print the JSON string representation of the object
print(HeartbeatPingResponse.to_json())

# convert the object into a dict
heartbeat_ping_response_dict = heartbeat_ping_response_instance.to_dict()
# create an instance of HeartbeatPingResponse from a dict
heartbeat_ping_response_from_dict = HeartbeatPingResponse.from_dict(heartbeat_ping_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


