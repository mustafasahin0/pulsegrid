# DeploymentRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**commit_sha** | **str** |  | 
**deployed_at** | **datetime** |  | 
**deployed_by** | **str** |  | 
**environment** | **str** |  | 
**id** | **int** |  | 
**org_id** | **int** |  | 
**service_id** | **int** |  | 
**status** | **str** |  | 
**summary** | **str** |  | 
**version** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.deployment_read import DeploymentRead

# TODO update the JSON string below
json = "{}"
# create an instance of DeploymentRead from a JSON string
deployment_read_instance = DeploymentRead.from_json(json)
# print the JSON string representation of the object
print(DeploymentRead.to_json())

# convert the object into a dict
deployment_read_dict = deployment_read_instance.to_dict()
# create an instance of DeploymentRead from a dict
deployment_read_from_dict = DeploymentRead.from_dict(deployment_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


