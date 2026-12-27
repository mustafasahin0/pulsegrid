# HeartbeatRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**expected_interval_seconds** | **int** |  | 
**grace_seconds** | **int** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**last_payload** | **str** |  | [optional] 
**last_ping_at** | **datetime** |  | [optional] 
**last_ping_ip** | **str** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**status** | **str** |  | 
**token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.heartbeat_read import HeartbeatRead

# TODO update the JSON string below
json = "{}"
# create an instance of HeartbeatRead from a JSON string
heartbeat_read_instance = HeartbeatRead.from_json(json)
# print the JSON string representation of the object
print(HeartbeatRead.to_json())

# convert the object into a dict
heartbeat_read_dict = heartbeat_read_instance.to_dict()
# create an instance of HeartbeatRead from a dict
heartbeat_read_from_dict = HeartbeatRead.from_dict(heartbeat_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


