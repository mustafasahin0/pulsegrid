# DeploymentCorrelateResponse

Deployments that could have caused an incident.  ``deployments`` are the org's deployments that landed within ``window_minutes`` before the incident started — narrowed to the incident's services (plus org-wide, service-less deployments) when the incident's monitor belongs to catalog services.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**deployments** | [**List[DeploymentRead]**](DeploymentRead.md) |  | 
**incident_id** | **int** |  | 
**incident_started_at** | **datetime** |  | 
**incident_title** | **str** |  | 
**window_minutes** | **int** |  | 
**window_start** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.deployment_correlate_response import DeploymentCorrelateResponse

# TODO update the JSON string below
json = "{}"
# create an instance of DeploymentCorrelateResponse from a JSON string
deployment_correlate_response_instance = DeploymentCorrelateResponse.from_json(json)
# print the JSON string representation of the object
print(DeploymentCorrelateResponse.to_json())

# convert the object into a dict
deployment_correlate_response_dict = deployment_correlate_response_instance.to_dict()
# create an instance of DeploymentCorrelateResponse from a dict
deployment_correlate_response_from_dict = DeploymentCorrelateResponse.from_dict(deployment_correlate_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


