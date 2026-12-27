# SlaReport


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**days** | **int** |  | 
**generated_at** | **datetime** |  | 
**monitors** | [**List[SlaMonitorRow]**](SlaMonitorRow.md) |  | 
**org_name** | **str** |  | 
**org_slug** | **str** |  | 
**summary** | [**SlaSummary**](SlaSummary.md) |  | 

## Example

```python
from pulsegrid_sdk.models.sla_report import SlaReport

# TODO update the JSON string below
json = "{}"
# create an instance of SlaReport from a JSON string
sla_report_instance = SlaReport.from_json(json)
# print the JSON string representation of the object
print(SlaReport.to_json())

# convert the object into a dict
sla_report_dict = sla_report_instance.to_dict()
# create an instance of SlaReport from a dict
sla_report_from_dict = SlaReport.from_dict(sla_report_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


