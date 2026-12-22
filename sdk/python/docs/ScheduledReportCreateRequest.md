# ScheduledReportCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**cadence** | **str** |  | 
**name** | **str** |  | 
**recipients** | **List[str]** |  | [optional] 
**report_type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.scheduled_report_create_request import ScheduledReportCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ScheduledReportCreateRequest from a JSON string
scheduled_report_create_request_instance = ScheduledReportCreateRequest.from_json(json)
# print the JSON string representation of the object
print(ScheduledReportCreateRequest.to_json())

# convert the object into a dict
scheduled_report_create_request_dict = scheduled_report_create_request_instance.to_dict()
# create an instance of ScheduledReportCreateRequest from a dict
scheduled_report_create_request_from_dict = ScheduledReportCreateRequest.from_dict(scheduled_report_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


