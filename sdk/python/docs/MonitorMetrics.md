# MonitorMetrics


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**days** | **int** |  | 
**generated_at** | **datetime** |  | 
**monitor_id** | **int** |  | 
**overall** | [**LatencyMetrics**](LatencyMetrics.md) |  | 
**regions** | [**Dict[str, LatencyMetrics]**](LatencyMetrics.md) |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_metrics import MonitorMetrics

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorMetrics from a JSON string
monitor_metrics_instance = MonitorMetrics.from_json(json)
# print the JSON string representation of the object
print(MonitorMetrics.to_json())

# convert the object into a dict
monitor_metrics_dict = monitor_metrics_instance.to_dict()
# create an instance of MonitorMetrics from a dict
monitor_metrics_from_dict = MonitorMetrics.from_dict(monitor_metrics_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


