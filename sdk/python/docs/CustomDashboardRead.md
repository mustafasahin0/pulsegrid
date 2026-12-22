# CustomDashboardRead

Dashboard as returned by the API (``widgets`` reads the model property).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | 
**description** | **str** |  | 
**id** | **int** |  | 
**is_public** | **bool** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**share_token** | **str** |  | 
**updated_at** | **datetime** |  | 
**widgets** | [**List[DashboardWidget]**](DashboardWidget.md) |  | 

## Example

```python
from pulsegrid_sdk.models.custom_dashboard_read import CustomDashboardRead

# TODO update the JSON string below
json = "{}"
# create an instance of CustomDashboardRead from a JSON string
custom_dashboard_read_instance = CustomDashboardRead.from_json(json)
# print the JSON string representation of the object
print(CustomDashboardRead.to_json())

# convert the object into a dict
custom_dashboard_read_dict = custom_dashboard_read_instance.to_dict()
# create an instance of CustomDashboardRead from a dict
custom_dashboard_read_from_dict = CustomDashboardRead.from_dict(custom_dashboard_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


