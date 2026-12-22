# CustomDashboardPatchRequest

Partial update — only the fields present in the payload change.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**is_public** | **bool** |  | [optional] 
**name** | **str** |  | [optional] 
**widgets** | [**List[DashboardWidget]**](DashboardWidget.md) |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.custom_dashboard_patch_request import CustomDashboardPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of CustomDashboardPatchRequest from a JSON string
custom_dashboard_patch_request_instance = CustomDashboardPatchRequest.from_json(json)
# print the JSON string representation of the object
print(CustomDashboardPatchRequest.to_json())

# convert the object into a dict
custom_dashboard_patch_request_dict = custom_dashboard_patch_request_instance.to_dict()
# create an instance of CustomDashboardPatchRequest from a dict
custom_dashboard_patch_request_from_dict = CustomDashboardPatchRequest.from_dict(custom_dashboard_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


