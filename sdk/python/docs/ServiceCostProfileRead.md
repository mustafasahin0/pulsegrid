# ServiceCostProfileRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**affected_users_estimate** | **int** |  | 
**cost_per_minute_usd** | **float** |  | 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**service_id** | **int** |  | [optional] 
**sla_penalty_per_hour_usd** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.service_cost_profile_read import ServiceCostProfileRead

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceCostProfileRead from a JSON string
service_cost_profile_read_instance = ServiceCostProfileRead.from_json(json)
# print the JSON string representation of the object
print(ServiceCostProfileRead.to_json())

# convert the object into a dict
service_cost_profile_read_dict = service_cost_profile_read_instance.to_dict()
# create an instance of ServiceCostProfileRead from a dict
service_cost_profile_read_from_dict = ServiceCostProfileRead.from_dict(service_cost_profile_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


