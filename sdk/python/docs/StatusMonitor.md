# StatusMonitor


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**daily_buckets** | [**List[StatusDailyBucket]**](StatusDailyBucket.md) |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**last_checked_at** | **datetime** |  | [optional] 
**last_status** | **str** |  | [optional] 
**name** | **str** |  | 
**uptime_percent_24h** | **float** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.status_monitor import StatusMonitor

# TODO update the JSON string below
json = "{}"
# create an instance of StatusMonitor from a JSON string
status_monitor_instance = StatusMonitor.from_json(json)
# print the JSON string representation of the object
print(StatusMonitor.to_json())

# convert the object into a dict
status_monitor_dict = status_monitor_instance.to_dict()
# create an instance of StatusMonitor from a dict
status_monitor_from_dict = StatusMonitor.from_dict(status_monitor_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


