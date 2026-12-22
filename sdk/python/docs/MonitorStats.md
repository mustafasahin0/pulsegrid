# MonitorStats


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**avg_latency_ms** | **float** |  | 
**degraded_checks** | **int** |  | [optional] [default to 0]
**down_checks** | **int** |  | 
**last_status** | **str** |  | 
**monitor_id** | **int** |  | 
**total_checks** | **int** |  | 
**up_checks** | **int** |  | 
**uptime_percent** | **float** |  | 
**window_hours** | **int** |  | [optional] [default to 24]

## Example

```python
from pulsegrid_sdk.models.monitor_stats import MonitorStats

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorStats from a JSON string
monitor_stats_instance = MonitorStats.from_json(json)
# print the JSON string representation of the object
print(MonitorStats.to_json())

# convert the object into a dict
monitor_stats_dict = monitor_stats_instance.to_dict()
# create an instance of MonitorStats from a dict
monitor_stats_from_dict = MonitorStats.from_dict(monitor_stats_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


