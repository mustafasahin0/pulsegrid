# HeartbeatCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**expected_interval_seconds** | **int** |  | [optional] [default to 3600]
**grace_seconds** | **int** |  | [optional] [default to 60]
**name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.heartbeat_create_request import HeartbeatCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of HeartbeatCreateRequest from a JSON string
heartbeat_create_request_instance = HeartbeatCreateRequest.from_json(json)
# print the JSON string representation of the object
print(HeartbeatCreateRequest.to_json())

# convert the object into a dict
heartbeat_create_request_dict = heartbeat_create_request_instance.to_dict()
# create an instance of HeartbeatCreateRequest from a dict
heartbeat_create_request_from_dict = HeartbeatCreateRequest.from_dict(heartbeat_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


