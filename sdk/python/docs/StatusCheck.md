# StatusCheck


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**checked_at** | **datetime** |  | 
**latency_ms** | **int** |  | [optional] 
**monitor_id** | **int** |  | 
**monitor_name** | **str** |  | 
**status** | **str** |  | 
**status_code** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.status_check import StatusCheck

# TODO update the JSON string below
json = "{}"
# create an instance of StatusCheck from a JSON string
status_check_instance = StatusCheck.from_json(json)
# print the JSON string representation of the object
print(StatusCheck.to_json())

# convert the object into a dict
status_check_dict = status_check_instance.to_dict()
# create an instance of StatusCheck from a dict
status_check_from_dict = StatusCheck.from_dict(status_check_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


