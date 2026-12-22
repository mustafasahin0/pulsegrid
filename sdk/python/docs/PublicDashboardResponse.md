# PublicDashboardResponse

Read-only public view — never carries the share token or org id.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | 
**generated_at** | **datetime** |  | 
**id** | **int** |  | 
**name** | **str** |  | 
**org_name** | **str** |  | 
**widgets** | [**List[WidgetData]**](WidgetData.md) |  | 

## Example

```python
from pulsegrid_sdk.models.public_dashboard_response import PublicDashboardResponse

# TODO update the JSON string below
json = "{}"
# create an instance of PublicDashboardResponse from a JSON string
public_dashboard_response_instance = PublicDashboardResponse.from_json(json)
# print the JSON string representation of the object
print(PublicDashboardResponse.to_json())

# convert the object into a dict
public_dashboard_response_dict = public_dashboard_response_instance.to_dict()
# create an instance of PublicDashboardResponse from a dict
public_dashboard_response_from_dict = PublicDashboardResponse.from_dict(public_dashboard_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


