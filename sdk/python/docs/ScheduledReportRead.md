# ScheduledReportRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**cadence** | **str** |  | 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**last_sent_at** | **datetime** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**recipients** | **List[str]** |  | 
**report_type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.scheduled_report_read import ScheduledReportRead

# TODO update the JSON string below
json = "{}"
# create an instance of ScheduledReportRead from a JSON string
scheduled_report_read_instance = ScheduledReportRead.from_json(json)
# print the JSON string representation of the object
print(ScheduledReportRead.to_json())

# convert the object into a dict
scheduled_report_read_dict = scheduled_report_read_instance.to_dict()
# create an instance of ScheduledReportRead from a dict
scheduled_report_read_from_dict = ScheduledReportRead.from_dict(scheduled_report_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


