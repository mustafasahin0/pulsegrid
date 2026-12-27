# DowntimeImpactReport


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**by_severity** | [**List[ImpactSeverityBreakdown]**](ImpactSeverityBreakdown.md) |  | 
**days** | **int** |  | 
**incident_count** | **int** |  | 
**total_cost_usd** | **float** |  | 
**total_downtime_minutes** | **float** |  | 
**total_impact_usd** | **float** |  | 
**total_sla_penalty_usd** | **float** |  | 
**window_start** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.downtime_impact_report import DowntimeImpactReport

# TODO update the JSON string below
json = "{}"
# create an instance of DowntimeImpactReport from a JSON string
downtime_impact_report_instance = DowntimeImpactReport.from_json(json)
# print the JSON string representation of the object
print(DowntimeImpactReport.to_json())

# convert the object into a dict
downtime_impact_report_dict = downtime_impact_report_instance.to_dict()
# create an instance of DowntimeImpactReport from a dict
downtime_impact_report_from_dict = DowntimeImpactReport.from_dict(downtime_impact_report_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


