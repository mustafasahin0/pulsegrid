# ServiceCostProfileCreateRequest

Register what a slice of the estate costs when it's down.  ``service_id`` optionally links the profile to a service (validated to exist within the org); an org-wide profile leaves it null and acts as the fallback for incidents no service profile covers.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**affected_users_estimate** | **int** |  | [optional] [default to 0]
**cost_per_minute_usd** | **float** |  | [optional] [default to 100.0]
**name** | **str** |  | 
**service_id** | **int** |  | [optional] 
**sla_penalty_per_hour_usd** | **float** |  | [optional] [default to 0.0]

## Example

```python
from pulsegrid_sdk.models.service_cost_profile_create_request import ServiceCostProfileCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceCostProfileCreateRequest from a JSON string
service_cost_profile_create_request_instance = ServiceCostProfileCreateRequest.from_json(json)
# print the JSON string representation of the object
print(ServiceCostProfileCreateRequest.to_json())

# convert the object into a dict
service_cost_profile_create_request_dict = service_cost_profile_create_request_instance.to_dict()
# create an instance of ServiceCostProfileCreateRequest from a dict
service_cost_profile_create_request_from_dict = ServiceCostProfileCreateRequest.from_dict(service_cost_profile_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


