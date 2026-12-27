# SlaMonitorRow


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**downtime_minutes** | **float** |  | 
**incident_count** | **int** |  | 
**monitor_id** | **int** |  | 
**name** | **str** |  | 
**total_checks** | **int** |  | 
**uptime_percent** | **float** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.sla_monitor_row import SlaMonitorRow

# TODO update the JSON string below
json = "{}"
# create an instance of SlaMonitorRow from a JSON string
sla_monitor_row_instance = SlaMonitorRow.from_json(json)
# print the JSON string representation of the object
print(SlaMonitorRow.to_json())

# convert the object into a dict
sla_monitor_row_dict = sla_monitor_row_instance.to_dict()
# create an instance of SlaMonitorRow from a dict
sla_monitor_row_from_dict = SlaMonitorRow.from_dict(sla_monitor_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


