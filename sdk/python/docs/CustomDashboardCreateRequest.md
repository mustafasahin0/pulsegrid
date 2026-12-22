# CustomDashboardCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**name** | **str** |  | 
**widgets** | [**List[DashboardWidget]**](DashboardWidget.md) |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.custom_dashboard_create_request import CustomDashboardCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of CustomDashboardCreateRequest from a JSON string
custom_dashboard_create_request_instance = CustomDashboardCreateRequest.from_json(json)
# print the JSON string representation of the object
print(CustomDashboardCreateRequest.to_json())

# convert the object into a dict
custom_dashboard_create_request_dict = custom_dashboard_create_request_instance.to_dict()
# create an instance of CustomDashboardCreateRequest from a dict
custom_dashboard_create_request_from_dict = CustomDashboardCreateRequest.from_dict(custom_dashboard_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


