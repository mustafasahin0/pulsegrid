# ScheduledReportPatchRequest

Partial update — every column is NOT NULL, so an explicit null on any field is a 422.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**cadence** | **str** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**name** | **str** |  | [optional] 
**recipients** | **List[str]** |  | [optional] 
**report_type** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.scheduled_report_patch_request import ScheduledReportPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ScheduledReportPatchRequest from a JSON string
scheduled_report_patch_request_instance = ScheduledReportPatchRequest.from_json(json)
# print the JSON string representation of the object
print(ScheduledReportPatchRequest.to_json())

# convert the object into a dict
scheduled_report_patch_request_dict = scheduled_report_patch_request_instance.to_dict()
# create an instance of ScheduledReportPatchRequest from a dict
scheduled_report_patch_request_from_dict = ScheduledReportPatchRequest.from_dict(scheduled_report_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


