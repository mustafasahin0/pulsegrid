# NoisiestMonitorStats

One monitor's incident-noise profile plus tuning suggestions.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**fast_auto_resolved_count** | **int** |  | 
**flap_count** | **int** |  | 
**incident_count** | **int** |  | 
**monitor_id** | **int** |  | 
**name** | **str** |  | 
**suggestions** | **List[str]** |  | 

## Example

```python
from pulsegrid_sdk.models.noisiest_monitor_stats import NoisiestMonitorStats

# TODO update the JSON string below
json = "{}"
# create an instance of NoisiestMonitorStats from a JSON string
noisiest_monitor_stats_instance = NoisiestMonitorStats.from_json(json)
# print the JSON string representation of the object
print(NoisiestMonitorStats.to_json())

# convert the object into a dict
noisiest_monitor_stats_dict = noisiest_monitor_stats_instance.to_dict()
# create an instance of NoisiestMonitorStats from a dict
noisiest_monitor_stats_from_dict = NoisiestMonitorStats.from_dict(noisiest_monitor_stats_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


