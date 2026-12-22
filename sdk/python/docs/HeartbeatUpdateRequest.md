# HeartbeatUpdateRequest

Partial update — omitted fields are untouched.  Every patchable column is NOT NULL on ``Heartbeat`` (the status / last-ping columns are owned by the ping ingest and the check worker), so an explicit ``null`` is rejected with a 422 rather than being written into the row and failing at commit (#133).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**expected_interval_seconds** | **int** |  | [optional] 
**grace_seconds** | **int** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**name** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.heartbeat_update_request import HeartbeatUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of HeartbeatUpdateRequest from a JSON string
heartbeat_update_request_instance = HeartbeatUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(HeartbeatUpdateRequest.to_json())

# convert the object into a dict
heartbeat_update_request_dict = heartbeat_update_request_instance.to_dict()
# create an instance of HeartbeatUpdateRequest from a dict
heartbeat_update_request_from_dict = HeartbeatUpdateRequest.from_dict(heartbeat_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


