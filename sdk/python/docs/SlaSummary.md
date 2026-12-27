# SlaSummary


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**avg_uptime_percent** | **float** |  | [optional] 
**monitor_count** | **int** |  | 
**total_checks** | **int** |  | 
**total_downtime_minutes** | **float** |  | 
**total_incidents** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.sla_summary import SlaSummary

# TODO update the JSON string below
json = "{}"
# create an instance of SlaSummary from a JSON string
sla_summary_instance = SlaSummary.from_json(json)
# print the JSON string representation of the object
print(SlaSummary.to_json())

# convert the object into a dict
sla_summary_dict = sla_summary_instance.to_dict()
# create an instance of SlaSummary from a dict
sla_summary_from_dict = SlaSummary.from_dict(sla_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


