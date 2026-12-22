# DeploymentCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**commit_sha** | **str** |  | [optional] 
**deployed_at** | **datetime** |  | [optional] 
**deployed_by** | **str** |  | [optional] 
**environment** | **str** |  | [optional] [default to 'production']
**service_id** | **int** |  | [optional] 
**status** | **str** |  | [optional] [default to 'succeeded']
**summary** | **str** |  | [optional] 
**version** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.deployment_create_request import DeploymentCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of DeploymentCreateRequest from a JSON string
deployment_create_request_instance = DeploymentCreateRequest.from_json(json)
# print the JSON string representation of the object
print(DeploymentCreateRequest.to_json())

# convert the object into a dict
deployment_create_request_dict = deployment_create_request_instance.to_dict()
# create an instance of DeploymentCreateRequest from a dict
deployment_create_request_from_dict = DeploymentCreateRequest.from_dict(deployment_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


